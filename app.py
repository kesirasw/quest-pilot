import asyncio
import os
import uuid
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pathlib import Path
from patrol import patrol

app = FastAPI()
runs = {}
tasks = set()

async def execute(run):
    run["status"] = "running"
    try:
        run["observation"] = await patrol(run["origin"],run["events"])
        run["status"] = "completed" if run["observation"].get("termination") == "finished" else "incomplete"
    except Exception as exc:
        run["status"] = "failed"
        run["error"] = type(exc).__name__

@app.get("/", response_class=HTMLResponse)
def dashboard():
    return Path("dashboard.html").read_text()

@app.get("/patrols")
def history():
    return list(runs.values())

@app.post("/patrols", status_code=202)
async def start():
    origin = os.environ.get("QP_ALLOWED_ORIGIN")
    if not origin:
        raise HTTPException(503,"Configure an authorised sandbox origin")
    if any(r["status"] in ("queued","running") for r in runs.values()):
        raise HTTPException(409,"A patrol is already active")
    if len(runs)>=100:
        raise HTTPException(429,"Local run limit reached; restart to clear")
    run = {"id":str(uuid.uuid4()),"origin":origin,"status":"queued","events":[],"observation":None}
    runs[run["id"]] = run
    task = asyncio.create_task(execute(run))
    tasks.add(task)
    task.add_done_callback(tasks.discard)
    return run
