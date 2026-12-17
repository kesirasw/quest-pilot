"""Loopback-only container acceptance check. No secrets in command arguments."""
import base64
import json
from pathlib import Path
import sys
import time
import urllib.request
import uuid


def smoke(name, key):
    origin = "http://127.0.0.1:8017"
    auth = base64.b64encode((name+":"+key).encode()).decode()
    nonce = uuid.uuid4().hex

    def fetch(path, method="GET"):
        request = urllib.request.Request(origin+path,method=method,headers={
            "Authorization":"Basic "+auth, "X-QuestPilot":"1","Idempotency-Key":nonce})
        with urllib.request.urlopen(request,timeout=5) as response:
            return response.read()

    batch = json.loads(fetch("/benchmark/replay","POST"))["batch"]
    assert json.loads(fetch("/benchmark/replay","POST"))["batch"]==batch
    deadline = time.monotonic()+100
    while time.monotonic()<deadline:
        jobs = [j for j in json.loads(fetch("/patrols")) if j["batch"]==batch]
        if any(j["status"]=="failed" for j in jobs):
            raise RuntimeError([j.get("error") for j in jobs])
        if len(jobs)==2 and all(j["status"]=="completed" for j in jobs):
            for j in jobs:
                assert j["verified_artifacts"]>0
                assert fetch("/evidence/"+j["id"]+"/1").startswith(b"\x89PNG")
            print("Passed authenticated pair, idempotency and screenshot delivery")
            return
        time.sleep(1)
    raise TimeoutError("Scripted pair timed out")


if __name__=="__main__":
    smoke(sys.argv[1],Path(sys.argv[2]).read_text().strip())
