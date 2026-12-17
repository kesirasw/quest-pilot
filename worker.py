"""Separate worker entry point. One active job per tenant, no automatic paid retries."""
import asyncio
from contextlib import suppress
import os
from pathlib import Path
import time
import uuid

from guest import registry, compare_prices
from investigation import investigate
from artifacts import check_run
from benchmark import evaluate, storefront
from engine import totals, evidence_root, LIMITS
from patrol import patrol
from storage import Store
from profiles import configured_profile, limits


async def execute(run, variant):
    run.update(status="running", started=time.time())
    try:
        domain = run.get("domain","store")
        fixture = storefront(variant,domain) if variant is not None else None
        result = await asyncio.wait_for(
            patrol(run["origin"],run["events"],run["provider"],fixture,domain=domain,
                   **({"compare":True} if run.get("compare") else {})),
            timeout=limits(configured_profile(run["origin"],fixture))["seconds"]+90)
        run["verified_artifacts"] = check_run(run,evidence_root.get().resolve())
        if run["provider"]!="replay":
            run["investigation"] = investigate(result,run["events"])
        run["observation"] = result
        evaluate(run,variant)
        if run.get("compare"):
            error = compare_prices(domain, result, run["events"])
            run["price_check"] = error or "Verified both prices and the lower-price selection"
            if error and run.get("goal_achieved"):
                run.update(status="incomplete", goal_achieved=False, classification="comparison_unverified")
    except asyncio.CancelledError:
        run.update(status="failed",error="WorkerStopped",classification="infrastructure_failure")
        raise
    except Exception as exc:
        run.update(status="failed",error=type(exc).__name__,classification="infrastructure_failure")
    finally:
        run["duration"] = round(time.time()-run["started"],2)
        if variant is not None:
            run["fixture"] = "Defective" if variant else "Healthy"
        run["metrics"] = totals(run["events"],run["provider"])


async def process(store, worker, claim):
    tenant,job,variant = claim
    if variant is None and registry(tenant).get(job.get("domain")) != job["origin"] and (os.getenv("QP_TARGET_TENANT")!=tenant or
                            os.getenv("QP_ALLOWED_ORIGIN")!=job["origin"]):
        job.update(status="failed",error="TargetNotAuthorised",classification="policy_denied")
        store.save(worker,job,final=True)
        return
    token = evidence_root.set(store.folder(tenant,job["id"]))
    task = asyncio.create_task(execute(job,variant))
    try:
        while not task.done():
            await asyncio.wait([task],timeout=1)
            if not task.done() and store.save(worker,job)!="ok":
                task.cancel()
                break
        with suppress(asyncio.CancelledError):
            await task
    finally:
        if not task.done():
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
        if job["status"]=="running":
            job.update(status="failed",classification="infrastructure_failure",error="WorkerStopped")
        store.save(worker,job,final=True)
        evidence_root.reset(token)


async def serve(store):
    worker = uuid.uuid4().hex
    try:
        while True:
            claim = store.claim(worker)
            if claim:
                await process(store,worker,claim)
            else:
                await asyncio.sleep(1)
    finally:
        with store.db(True) as db:
            db.execute("DELETE FROM workers WHERE id=?",(worker,))


if __name__=="__main__":
    asyncio.run(serve(Store(Path(os.getenv("QP_DATA_DIR",".questpilot/data")))))
