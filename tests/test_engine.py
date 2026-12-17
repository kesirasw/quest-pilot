import asyncio
import json
from pathlib import Path

import pytest
from playwright.async_api import async_playwright

from benchmark import evaluate, score, ORIGIN
from engine import Engine, totals
from patrol import launch


def test_no_progress_and_argument_redaction(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    async def check():
        agent = Engine(None, ORIGIN, [], True)
        for _ in range(3):
            response = await agent.invoke("click",{"action":"click","value":"secret-data"})
            assert "error" in response
        assert "secret-data" not in json.dumps(agent.events)
        assert agent.result["termination"] == "no_progress"
        assert totals(agent.events,"test")["rejected_calls"] == 3
    asyncio.run(check())


def test_blocked_finish_cannot_pass():
    run = dict(provider="copilot",events=[dict(action="observe",evidence=1,state="a",text="Empty")],
               observation=dict(termination="finished",outcome="achieved",evidence=1,findings=[]))
    evaluate(run,False)
    assert run["execution_finished"] and not run["goal_achieved"]
    assert run["classification"] == "agent_failure" and "score" not in run
    run["observation"] = {"termination":"session_error"}
    evaluate(run,True)
    assert run["classification"] == "infrastructure_failure"


def test_recognition_confirmation_and_partial():
    finding = dict(field="Shipping",expected=8,observed=18,evidence=2,basis="Advertised $8",impact="$10 extra")
    state = dict(action="observe",text="Shipping $18\nTotal $60",evidence=2,state="b",screenshot="local.png")
    s = score(True,[finding],[state])
    assert s["recognition"]==1 and s["recall"]==1/3 and not s["confirmed"]
    state.update(reproduced=True,replay_screenshot="replayed.png")
    run = dict(provider="copilot",events=[state,dict(action="click",changed=True,after=2)],
               observation=dict(termination="finished",outcome="partial",evidence=2,findings=[finding]))
    evaluate(run,True)
    assert run["partial_evidence"]["confirmed"]==["delivery"]
    assert "score" not in run and run["status"]=="incomplete"


def test_cost_unknown_unless_configured(monkeypatch):
    events=[dict(action="usage",input_tokens=100,output_tokens=30,cached_tokens=50)]
    assert totals(events,"fake")["estimated_usd"] is None
    for key,value in {"INPUT":"2","OUTPUT":"4","CACHED":"1"}.items():
        monkeypatch.setenv("QP_FAKE_"+key+"_USD_PER_M",value)
    assert totals(events,"fake")["estimated_usd"]==pytest.approx(270/1e6)


def test_browser_semantics_and_recovery(tmp_path,monkeypatch):
    monkeypatch.chdir(tmp_path)
    async def check():
        async with async_playwright() as pw:
            if not Path(pw.chromium.executable_path).exists():
                pytest.skip("Install Chromium")
            browser = await pw.chromium.launch()
            try:
                page = await launch(browser,ORIGIN,"""<label>City<input></label>
                    <input aria-label="Region"><button type=button onclick="this.textContent='Done'">Preview</button>
                    <button type=button>Pay</button><input type=password><form><button>Submit</button></form>
                    <a href="https://invalid.example/">Away</a>""")
                e = Engine(page,ORIGIN,[],True)
                first = await e.invoke("observe",{})
                assert first["links"]==[]
                controls = first["controls"]
                assert [c["label"] for c in controls]==["City","Region","Preview"]
                batch = await e.invoke("batch",dict(edits=[dict(ref=x["ref"],value="demo") for x in controls[:2]]))
                assert batch["changed"] and e.actions==2
                before = e.current["controls"][-1]
                await e.invoke("observe",{})
                result = await e.invoke("click",dict(ref=before["ref"]))
                assert result["changed"] and any(x["action"]=="ref_recovered" for x in e.events)
                assert (await e.invoke("retrieve",dict(evidence=1)))["historical_text"]
                assert (await e.invoke("screenshot",{}))["captured"]==5
                blocked = await e.invoke("navigate",dict(url="https://invalid.example/"))
                assert not blocked["changed"] and page.url==ORIGIN
            finally:
                await browser.close()
    asyncio.run(check())


def test_recovery_requires_continuity_and_unused_target(tmp_path,monkeypatch):
    monkeypatch.chdir(tmp_path)
    engine=Engine(None,ORIGIN,[],True)
    def button(n,label="Next"):
        return dict(ref=str(n),label=label,operation="click")
    engine.current={"controls":[button(4)]}
    engine.recent_controls.extend([[button(1)],[button(2)],[button(3)]])
    assert engine.recover("1","click")==button(4)
    engine.used_refs.add("2")
    assert engine.recover("1","click") is None
    engine.used_refs.clear()
    engine.recent_controls[1]=[button(2),button(5)]
    assert engine.recover("1","click") is None
    engine.recent_controls[1]=[button(2,"Different")]
    assert engine.recover("1","click") is None
    engine.recent_controls[1]=[]
    assert engine.recover("1","click") is None
