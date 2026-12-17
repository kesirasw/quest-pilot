import asyncio
from pathlib import Path

import pytest
from playwright.async_api import async_playwright

from benchmark import DOMAINS, ORIGIN, score, storefront, evaluate
from engine import Engine
from patrol import launch, reproduce
from replay import replay


@pytest.mark.parametrize("domain",list(DOMAINS))
def test_pair_and_reproduction(domain,tmp_path,monkeypatch):
    monkeypatch.chdir(tmp_path)
    async def check():
        async with async_playwright() as pw:
            if not Path(pw.chromium.executable_path).exists():
                pytest.skip("Install Playwright Chromium")
            browser = await pw.chromium.launch()
            first = []
            try:
                for variant in (False,True):
                    html = storefront(variant,domain)
                    page = await launch(browser, ORIGIN,html)
                    events = []
                    eng = Engine(page,ORIGIN,events,True)
                    first.append(await eng.invoke("observe",{}))

                    async def observe():
                        return eng.current

                    async def act(d):
                        fields = {"ref":d["ref"]}
                        if d["operation"]!="click":
                            fields["value"]=d["value"]
                        return await eng.invoke(d["operation"],fields)

                    report = await replay(observe,act,events,domain)
                    assert len(report["findings"])==(len(DOMAINS[domain]) if variant else 0)
                    assert all(e["changed"] for e in events if "changed" in e)
                    if variant:
                        await reproduce(browser,ORIGIN,html,eng)
                        assert all(e["reproduced"] for e in eng.states)
                    metrics = score(variant,report["findings"],events,domain)
                    assert metrics["fp"]==metrics["fn"]==0
                    assert len(metrics["exposed"])==len(report["findings"])
                    run = dict(domain=domain,provider="mock",events=events,
                               observation=dict(report,outcome="achieved",evidence=eng.current["evidence"]))
                    evaluate(run,variant)
                    assert run["goal_achieved"]
                assert first[0]==first[1]
            finally:
                await browser.close()
    asyncio.run(check())
