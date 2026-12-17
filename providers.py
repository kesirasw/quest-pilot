"""Both providers reason independently over the same typed tools."""
import json
import os

from contracts import INSTRUCTIONS, TOOLS
from engine import LIMITS


async def openai_loop(engine, objective):
    from openai import AsyncOpenAI
    tools = [dict(type="function", function=dict(name=k,description=v.__doc__,
             parameters=v.model_json_schema())) for k,v in TOOLS.items()]
    recent = []
    tokens = 0
    async with AsyncOpenAI(timeout=45,max_retries=0) as client:
        while not engine.result:
            budget = getattr(engine, "limits", LIMITS)["tokens"]
            if tokens >= budget:
                engine.end("token_budget")
                break
            # Compact earlier turns into goal, action summary and latest observation.
            context = dict(goal=engine.goal, recent=recent[-4:], current=engine.view() if engine.current else None)
            reply = await client.chat.completions.create(
                model=os.getenv("QP_MODEL","gpt-4.1-mini"), tools=tools, tool_choice="required",
                parallel_tool_calls=False, max_completion_tokens=1800,
                messages=[{"role":"system","content":objective},
                          {"role":"user","content":json.dumps(context)}])
            u = reply.usage
            if u is None:
                engine.end("missing_usage")
                return
            engine.events.append(dict(action="usage",model=reply.model,input_tokens=u.prompt_tokens,
                output_tokens=u.completion_tokens,cached_tokens=getattr(u.prompt_tokens_details,"cached_tokens",None)))
            tokens += u.total_tokens
            if tokens >= budget:
                engine.end("token_budget")
                return
            calls = reply.choices[0].message.tool_calls
            if not calls:
                engine.end("incomplete")
                return
            f = calls[0].function
            try:
                raw = json.loads(f.arguments)
            except ValueError:
                raw = None
            result = await engine.invoke(f.name,raw)
            # The full current observation is already in context. Only keep compact feedback.
            summary = {k:v for k,v in result.items() if k in {
                "changed","label","error","operation","historical_text","captured"}}
            recent.append(dict(tool=f.name,result=json.dumps(summary)[:600]))
            recent = recent[-4:]
            if tokens >= budget:
                engine.end("token_budget")


async def run_agent(provider, engine, objective):
    if provider == "copilot":
        from copilot_runtime import run_copilot as runner
    elif provider == "openai":
        runner = openai_loop
    else:
        raise ValueError("Unsupported provider")
    await runner(engine, objective + INSTRUCTIONS)
