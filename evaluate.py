"""Operator-run experiments, separate from the dashboard job queue."""
import argparse
import asyncio
from concurrent.futures import ProcessPoolExecutor, as_completed
import hashlib
import json
from pathlib import Path
import random
import uuid

from benchmark import DOMAINS, ORIGIN
from patrol import VIEWER
from worker import execute


def plan(provider, domains, repeats):
    jobs = []
    for pair in range(1,repeats+1):
        block = []
        for domain in domains:
            for variant in ([None] if domain=="viewer" else [False,True]):
                block.append(dict(id=uuid.uuid4().hex, domain=domain, provider=provider,
                                  pair=pair, variant=variant))
        random.SystemRandom().shuffle(block)
        jobs.extend(block)
    return jobs


def fingerprint():
    files = [*Path("prompts").glob("*.md"), *Path("fixtures").glob("*.html"), Path("store.html")]
    files += [Path(p+".py") for p in ("engine","contracts","providers","copilot_runtime",
              "patrol","worker","browser_tools","benchmark","investigation","policy")]
    return hashlib.sha256(b"".join(f.read_bytes() for f in sorted(files))).hexdigest()


def run_one(folder, index, job):
    target = folder/f"{index}.json"
    if target.exists():
        return "saved"
    try:
        (folder/f"{index}.started").touch(exist_ok=False)
    except FileExistsError:
        return "previously started; review manually"
    item = dict(job, batch=folder.name,events=[])
    variant = item.pop("variant")
    item["origin"] = VIEWER if variant is None else ORIGIN
    asyncio.run(execute(item,variant))
    temp = target.with_suffix(".tmp")
    temp.write_text(json.dumps(item),encoding="utf-8")
    temp.replace(target)
    return item["status"]+" "+str(item.get("error",""))


def campaign(args):
    if args.resume:
        folder = args.resume
        manifest = json.loads((folder/"plan.json").read_text(encoding="utf-8"))
        if manifest["fingerprint"]!=fingerprint() or manifest["provider"]!=args.provider:
            raise ValueError("Provider or evaluation code changed")
    else:
        domains = ["viewer"] if args.viewer else list(DOMAINS) if args.domain=="all" else [args.domain]
        if args.viewer and args.provider=="replay":
            raise ValueError("Viewer requires an agent")
        folder = Path("evidence")/("batch-"+uuid.uuid4().hex[:10])
        folder.mkdir(parents=True)
        manifest = dict(provider=args.provider,fingerprint=fingerprint(),
                        jobs=plan(args.provider,domains,args.pairs))
        (folder/"plan.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    jobs = manifest["jobs"]
    print(folder,len(jobs),"planned",flush=True)
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        # Waves keep failures bounded and prevent a queue of already-dispatched paid calls.
        pending = [(i,j) for i,j in enumerate(jobs) if not (folder/f"{i}.started").exists()]
        failures = 0
        for start in range(0,len(pending),args.workers):
            futures = {pool.submit(run_one,folder,i,j):i for i,j in pending[start:start+args.workers]}
            for future in as_completed(futures):
                status = future.result()
                print(futures[future],status,flush=True)
                failures = failures+1 if status.startswith("failed") else 0
            if failures >= 3:
                raise RuntimeError("Three infrastructure failures. Review before resuming.")
    if any(not (folder/f"{i}.json").exists() for i in range(len(jobs))):
        raise RuntimeError("An interrupted attempt has no result. No automatic retries.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("provider",choices=["openai","copilot","replay"])
    parser.add_argument("--pairs",type=int,choices=range(1,6),default=1)
    parser.add_argument("--workers",type=int,choices=range(1,4),default=1)
    parser.add_argument("--resume",type=Path)
    group=parser.add_mutually_exclusive_group()
    group.add_argument("--domain",choices=[*DOMAINS,"all"],default="store")
    group.add_argument("--viewer",action="store_true")
    campaign(parser.parse_args())
