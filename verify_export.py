"""Check saved synthetic store observations independently. Never replay an external URL."""
import argparse
import asyncio
import json
from pathlib import Path

from playwright.async_api import async_playwright

from benchmark import ORIGIN, storefront
from engine import Engine
from patrol import launch


async def verify(path):
    run = json.loads(path.read_text(encoding="utf-8"))
    if run["origin"] not in (ORIGIN,"https://store.test/") or run["fixture"] not in {"Healthy","Defective"}:
        raise ValueError("Only built-in stores supported")
    folder = Path(run["observation"]["evidence_path"]).resolve()
    if not folder.is_relative_to(Path("evidence").resolve()):
        raise ValueError("Expected local evidence directory")
    snapshots = {e["evidence"]:e for e in run["events"] if e["action"]=="observe"}
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            page = await launch(browser,run["origin"],storefront(run["fixture"]=="Defective",run.get('domain','store')))
            engine = Engine(page,run["origin"],[],True)
            await engine.snapshot()
            matches = {}
            ordered = sorted((e for e in run["events"] if e.get("changed") or e["action"]=="observe"),
                             key=lambda e:(e.get("after",e.get("evidence")),e["action"]=="observe"))
            for event in ordered:
                if event["action"]=="observe":
                    if engine.states[-1]["state"] == event["state"]:
                        matches[event["evidence"]] = engine.states[-1].get("screenshot")
                    else:
                        raise ValueError("State mismatch at observation "+str(event["evidence"]))
                    continue
                if not event.get("changed"):
                    continue
                name = event["action"]
                if name not in {"click","select","fill"}:
                    raise ValueError("Only local control changes can be checked")
                label = event["result"]["label"]
                control, = [c for c in engine.current["controls"] if c["operation"]==name and c["label"]==label]
                args = {"ref":control["ref"]}
                if name != "click":
                    after = int(event["after"])
                    snapshot = json.loads((folder/f"{after}.json").read_text(encoding="utf-8"))
                    args["value"], = [c["value"] for c in snapshot["controls"] if c["label"]==label]
                result = await engine.invoke(name,args)
                if not result.get("changed"):
                    raise ValueError("Could not reproduce action")
            summary = dict(run=run["id"], matched=len(matches), total=len(snapshots), screenshots=matches)
            (engine.store/"verification.json").write_text(json.dumps(summary),encoding="utf-8")
            print(path,engine.store,len(matches),len(snapshots))
        finally:
            await browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("paths",type=Path,nargs="+")
    for source in parser.parse_args().paths:
        asyncio.run(verify(source))
