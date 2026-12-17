import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest

import copilot_runtime
from contracts import TOOLS
from engine import Engine


def test_tool_session(monkeypatch):
    pytest.importorskip("copilot")
    events = []

    class Session:
        def on(self, callback):
            self.emit = callback

        async def send(self, prompt):
            await self.tools["qp_observe"].handler(SimpleNamespace(arguments={}))
            await self.tools["qp_click"].handler(SimpleNamespace(arguments={
                "ref": "abc"}))
            await self.tools["qp_finish"].handler(SimpleNamespace(arguments={
                "goal": "browse", "report": "done", "findings": [], "evidence":1, "outcome":"achieved"}))
            self.emit(SimpleNamespace(type="assistant.usage",
                                      data=SimpleNamespace(input_tokens=14, output_tokens=7)))
            self.emit(SimpleNamespace(type="session.idle"))

        async def create_session(self, **options):
            assert options["system_message"]["content"] == "objective"
            self.tools = {tool.name: tool for tool in options["tools"]["definitions"]}
            assert set(self.tools) == {"qp_"+name for name in TOOLS}
            assert "action" not in self.tools["qp_click"].parameters["properties"]
            assert "ref" in self.tools["qp_click"].parameters["required"]
            assert set(options["tools"]["available_tools"]) == set(self.tools)
            hook = options["hooks"]["handlers"]["on_pre_tool_use"]
            assert await hook({"toolName": "shell"}, None) == {"permissionDecision": "deny"}
            return client()

    session = Session()

    @asynccontextmanager
    async def client():
        yield session

    async def invoke(name,d):
        events.append(name)
        if name=="finish":
            engine.end("finished",**d)
        return {}

    monkeypatch.setattr(copilot_runtime, "patrol_client", client)
    usage = []
    engine=Engine(None,"https://store.test/",usage,True)
    engine.invoke=invoke
    asyncio.run(copilot_runtime.run_copilot(engine, "objective"))
    assert engine.result["termination"] == "finished"
    assert events == ["observe", "click", "finish"]
    assert usage[0]["input_tokens"] == 14
