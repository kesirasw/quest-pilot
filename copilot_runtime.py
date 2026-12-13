"""Experimental native SDK agent loop, restricted to QuestPilot tools."""
import asyncio
import json
import os
from pathlib import Path
from pydantic import BaseModel, Field

class Action(BaseModel):
    action: str
    url: str = ""
    ref: str = ""
    operation: str = ""
    value: str = Field(default="",max_length=120)

class Report(BaseModel):
    goal: str = Field(max_length=500)
    report: str = Field(min_length=1,max_length=8000)

async def run_copilot(observe,act,events):
    from copilot import CopilotClient, define_tool
    from copilot.rpc import PermissionDecisionReject
    lock=asyncio.Lock()
    result={}
    calls=0
    names=["qp_observe","qp_act","qp_finish"]
    def consume(name):
        nonlocal calls
        if result or calls>=40:
            return False
        calls+=1
        events.append({"action":name,"calls":calls})
        return True

    @define_tool(description="Observe current browser page and available controls",skip_permission=True)
    async def qp_observe() -> str:
        async with lock:
            if not consume("observe"):
                return "Patrol ended or tool budget exhausted"
            return json.dumps(await observe())

    @define_tool(description="Navigate to an observed link or interact with a current control reference",skip_permission=True)
    async def qp_act(params: Action) -> str:
        async with lock:
            if not consume("act"):
                return "Patrol ended or tool budget exhausted"
            if params.action not in {"navigate","interact"}:
                return "Invalid action"
            return json.dumps(await act(params.model_dump()))

    @define_tool(description="Finish patrol with customer goal and evidence-based unconfirmed observations",skip_permission=True)
    async def qp_finish(params: Report) -> str:
        async with lock:
            if not consume("finish"):
                return "Patrol ended or tool budget exhausted"
            result.update(termination="finished",goal=params.goal,report=params.report,classification="unconfirmed")
            return "Report recorded. End the session."

    def deny(request,invocation):
        return PermissionDecisionReject(feedback="Only registered QuestPilot browser tools are permitted")

    async def pre_tool(data,invocation):
        return {"permissionDecision":"deny"} if data.get("toolName") not in names else None

    instructions=Path("prompts/customer.md").read_text()
    async with CopilotClient(mode="empty") as client:
        async with await client.create_session(
            model=os.getenv("QP_COPILOT_MODEL","auto"),
            tools={"definitions":[qp_observe,qp_act,qp_finish],"available_tools":names},
            permissions={"on_request":deny},
            hooks={"handlers":{"on_pre_tool_use":pre_tool}},
            system_message={"mode":"append","content":instructions},
        ) as session:
            idle=asyncio.Event()
            def on_event(event):
                kind=getattr(event.type,"value",event.type)
                if kind=="session.idle":
                    idle.set()
                if kind=="assistant.usage":
                    events.append({"action":"sdk_usage","data":str(event.data)[:1000]})
            session.on(on_event)
            await session.send("Explore the authorised application as a customer. Begin with qp_observe. Choose your own goal. Use only QuestPilot tools. Finish using qp_finish; stop if the tool budget is exhausted.")
            await asyncio.wait_for(idle.wait(),timeout=270)
    return dict(result or {"termination":"call_budget" if calls>=40 else "incomplete"},provider="copilot",tool_calls=calls)
