"""Exercise the provider boundary without credentials or browser network access."""
import asyncio
import json
from types import SimpleNamespace

import openai

from contracts import TOOLS
from providers import run_agent


def test_openai_uses_the_same_capabilities(monkeypatch):
    requests = []
    decisions = iter([("observe",{}), ("click",{"ref":"1"}), ("finish",{
        "goal":"try","outcome":"achieved","report":"done","evidence":2,"findings":[]})])

    class Client:
        def __init__(self, **kwargs):
            self.chat = SimpleNamespace(completions=self)

        async def __aenter__(self):
            return self

        async def __aexit__(self,*args):
            pass

        async def create(self, **kwargs):
            requests.append(kwargs)
            name, args = next(decisions)
            function = SimpleNamespace(name=name,arguments=json.dumps(args))
            message = SimpleNamespace(tool_calls=[SimpleNamespace(function=function)])
            usage = SimpleNamespace(prompt_tokens=10,completion_tokens=3,total_tokens=13,
                                    prompt_tokens_details=SimpleNamespace(cached_tokens=4))
            return SimpleNamespace(usage=usage, model="mock", choices=[SimpleNamespace(message=message)])

    class FakeEngine:
        events = []
        goal = ""
        result = current = None

        def view(self): return self.current

        async def invoke(self,name,args):
            if name == "finish":
                self.result = args
            self.current = {"text":"updated"}
            return self.current

    monkeypatch.setattr(openai,"AsyncOpenAI",Client)
    e = FakeEngine()
    asyncio.run(run_agent("openai",e,"same objective"))
    assert e.result["outcome"] == "achieved"
    assert {tool["function"]["name"] for tool in requests[0]["tools"]} == set(TOOLS)
    assert all(req["messages"][0]["content"].startswith("same objective") for req in requests)
    assert len(e.events)==3 and e.events[-1]["cached_tokens"]==4
