import asyncio
from harness import run_loop, State

def test_context_bounded():
    s=State()
    for _ in range(100):
        s.update({"memory":"x"*5000},"y"*1000)
    assert len(s.memory)==2000 and len(s.recent)==4

def test_budget():
    async def decide(_): return {"action":"observe"},(10,2)
    async def observe(): return {}
    async def act(_): return "ok"
    result=asyncio.run(run_loop(decide,observe,act,[],token_budget=12))
    assert result["termination"]=="token_budget"
    assert result["usage"]["calls"]==1

def test_finish():
    async def decide(_): return {"action":"finish","goal":"browse","report":"none"},(10,2)
    async def observe(): return {}
    async def act(_): raise AssertionError("unexpected action")
    result=asyncio.run(run_loop(decide,observe,act,[]))
    assert result["classification"]=="unconfirmed"
