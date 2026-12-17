"""Explicit local batch runner. Results stay under ignored evidence/."""
import argparse
import asyncio
import json
import random
import uuid
from pathlib import Path

from worker import execute
from benchmark import ORIGIN
from patrol import VIEWER


async def run(provider, repeats, viewer):
    variants = [None] if viewer else [True,False]*repeats
    random.SystemRandom().shuffle(variants)
    folder = Path("evidence") / ("batch-"+uuid.uuid4().hex[:10])
    folder.mkdir(parents=True)
    print(folder,flush=True)
    for i,variant in enumerate(variants):
        item = dict(id=uuid.uuid4().hex,batch=folder.name,origin=VIEWER if viewer else ORIGIN,
                    provider=provider,events=[])
        await execute(item,variant)
        (folder/f"{i}.json").write_text(json.dumps(item), encoding="utf-8")
        print(i, item.get("fixture"), item["status"],item.get("error"),item["metrics"],
              item.get("score",item.get("partial_evidence")),flush=True)
        if item["status"]=="failed":
            break


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("provider",choices=["openai","copilot","replay"])
    parser.add_argument("--pairs",type=int,choices=range(1,6),default=1)
    parser.add_argument("--viewer",action="store_true")
    args = parser.parse_args()
    asyncio.run(run(args.provider,args.pairs,args.viewer))
