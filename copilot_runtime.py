"""Native SDK provider with a closed tool list and no repository discovery."""
import asyncio
import json
import os
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path

from pydantic import ValidationError
from contracts import TOOLS
from engine import LIMITS


@asynccontextmanager
async def patrol_client():
    keyfile = os.getenv("QP_COPILOT_TOKEN_FILE")
    token = (Path(keyfile).read_text(encoding="utf-8-sig") if keyfile else os.getenv("QP_COPILOT_TOKEN","")).strip()
    if not token and os.getenv("QP_COPILOT_AUTH")!="cli":
        raise RuntimeError("Set QP_COPILOT_TOKEN in the QuestPilot server environment")
    from copilot import CopilotClient, InProcessRuntimeConnection
    if os.getenv("QP_COPILOT_AUTH") == "cli":
        async with CopilotClient(mode="coding-agent", github={"use_logged_in_user":True}) as client:
            yield client
        return
    with tempfile.TemporaryDirectory(prefix="questpilot-") as storage:
        async with CopilotClient(mode="empty", runtime=InProcessRuntimeConnection(base_directory=storage),
                                 github={"token": token}) as client:
            yield client


def sdk_tool(name, schema, engine):
    from copilot import define_tool

    async def handler(params, invocation):
        result = await engine.invoke(name, params.model_dump())
        return json.dumps(result, ensure_ascii=False)

    return define_tool(name="qp_"+name, description=schema.__doc__, handler=handler,
                       params_type=schema, skip_permission=True, defer="never")


async def run_copilot(engine, objective):
    from copilot.rpc import PermissionDecisionReject
    tools = [sdk_tool(k, v, engine) for k,v in TOOLS.items()]
    names = [tool.name for tool in tools]
    idle = asyncio.Event()
    usage = 0

    def deny(request, invocation):
        return PermissionDecisionReject(feedback="Only authorised browser tools are permitted")

    async def pre_tool(data, invocation):
        name = data.get("toolName", "")
        if name not in names or engine.result or data.get("parentAgentId"):
            return {"permissionDecision":"deny"}
        key = name[3:]
        raw = data.get("toolArgs", {})
        try:
            if isinstance(raw,str):
                raw = json.loads(raw)
            TOOLS[key].model_validate(raw)
        except json.JSONDecodeError:
            engine.reject(key,"Malformed tool argument JSON")
            return {"permissionDecision":"deny"}
        except ValidationError as exc:
            codes = sorted({err["type"] for err in exc.errors()})
            engine.reject(key, "Invalid parameters: " + ", ".join(codes), raw)
            return {"permissionDecision":"deny","permissionDecisionReason":"Check the tool schema and required fields."}

    def event(e):
        nonlocal usage
        kind = getattr(e.type,"value",e.type)
        if kind == "session.idle":
            idle.set()
        elif kind == "session.error":
            engine.end("session_error")
        elif kind == "assistant.usage":
            d = e.data
            engine.events.append(dict(action="usage", model=getattr(d,"model",None),
                input_tokens=d.input_tokens, output_tokens=d.output_tokens,
                cached_tokens=getattr(d,"cache_read_tokens",None)))
            usage += (d.input_tokens or 0)+(d.output_tokens or 0)
            if usage >= getattr(engine, "limits", LIMITS)["tokens"]:
                engine.end("token_budget")
        elif kind == "tool.execution_start":
            name = e.data.tool_name
            engine.events.append(dict(action="invocation", tool=name if name in names else "unknown"))
        elif kind == "tool.execution_complete" and not e.data.success:
            engine.events.append(dict(action="sdk_tool_error"))

    with tempfile.TemporaryDirectory(prefix="qp-session-") as cwd:
        async with patrol_client() as client:
            async with await client.create_session(
                model=os.getenv("QP_COPILOT_MODEL","auto"), working_directory=cwd,
                enable_config_discovery=False, skills={"enabled":False},
                extensions={"enabled":False}, agents={"included_builtin_agents":[]},
                mcp={"servers":{}, "enable_apps":False}, plugins={"directories":[]},
                state={"memory":{"enabled":False},"enable_cross_session_store":False,
                       "skip_embedding_retrieval":True,
                       "infinite_sessions":{"enabled":True,"background_compaction_threshold":0.55}},
                tools={"definitions":tools,"available_tools":names,"manage_schedule_enabled":False},
                permissions={"on_request":deny},
                hooks={"handlers":{"on_pre_tool_use":pre_tool},
                       "enable_repository_hooks":False,"enable_host_hooks":False},
                system_message={"mode":"replace","content":objective},
            ) as session:
                session.on(event)
                await session.send("Begin with qp_observe. Use only QuestPilot tools and end with qp_finish.")
                tasks = [asyncio.create_task(x.wait()) for x in (engine.stop,idle)]
                try:
                    await asyncio.wait(tasks,return_when=asyncio.FIRST_COMPLETED)
                    if engine.result and engine.result["termination"]=="finished":
                        try:
                            await asyncio.wait_for(idle.wait(), 4)
                        except asyncio.TimeoutError:
                            pass
                finally:
                    for task in tasks:
                        task.cancel()
                    await asyncio.gather(*tasks,return_exceptions=True)
                engine.end("incomplete")
