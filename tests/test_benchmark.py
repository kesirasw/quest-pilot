import asyncio

import pytest

import worker
from storage import Store
from access import User
from benchmark import ORIGIN, score, storefront
from patrol import patrol


def test_scoring_requires_snapshot_and_deduplicates():
    f = dict(field="Shipping", expected=8, observed=18, evidence=1)
    events = [dict(evidence=1, text="Shipping $18")]
    result = score(True, [f, f, dict(f, evidence=2), dict(f, expected=7)], events)
    assert (result["tp"], result["fp"], result["fn"], result["duplicates"]) == (1, 2, 2, 1)
    assert result["precision"] == result["recall"] == 1/3
    assert score(True, [f], [dict(evidence=1, text="Shipping $180")])["tp"] == 0
    assert score(False, [f], events)["fp"] == 1
    assert score(False, [], events)["recall"] is None


def test_comparison_is_paired(monkeypatch,tmp_path):
    store = Store(tmp_path)
    user = User("anna","alpha","operator")
    seen = []

    async def fake(origin, events, provider, fixture,domain):
        assert origin == ORIGIN
        seen.append((provider, fixture))
        events.extend([dict(action="observe", evidence=1, state="cart", text="Total $42"),
                       dict(action="click",changed=True,after=1)])
        return dict(termination="finished", outcome="achieved",evidence=1,findings=[])

    monkeypatch.setattr(worker,"patrol",fake)

    async def check():
        store.submit(user,"comparison-id",ORIGIN,["copilot","openai"],[True,False],8)
        while claim := store.claim("worker"):
            await worker.process(store,"worker",claim)

    asyncio.run(check())
    assert len(seen) == 4
    assert set(seen) == {(p, storefront(v)) for p in ["copilot","openai"] for v in (False, True)}
    assert sorted(r["score"]["fn"] for r in store.history(user.tenant)) == [0, 0, 3, 3]


def test_browser_pair():
    from pathlib import Path
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        if not Path(pw.chromium.executable_path).exists():
            pytest.skip("Install Playwright Chromium for browser regression checks")

    async def check():
        for variant in [False, True]:
            events = []
            result = await patrol(ORIGIN, events, "replay", storefront(variant))
            metrics = score(variant, result["findings"], events)
            assert metrics["fp"] == metrics["fn"] == 0
            assert metrics["tp"] == (3 if variant else 0)
            assert ("Total $67" if variant else "Total $44") in [e["text"] for e in events if e["action"]=="observe"][-1]

    asyncio.run(check())
