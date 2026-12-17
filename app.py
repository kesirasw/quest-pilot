"""Authenticated single-host pilot API."""
import asyncio
from contextlib import asynccontextmanager, suppress
import os
from pathlib import Path
import re
from typing import Literal
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse

from artifacts import checked_file
from guest import registry, DETAILS
from access import load, principal, require
from benchmark import ORIGIN
from policy import local_target
from storage import Capacity, Conflict, Store

ROOT = Path(__file__).resolve().parent


def configured_providers():
    names = {"replay"}
    if os.getenv("OPENAI_API_KEY","").strip():
        names.add("openai")
    if os.getenv("QP_COPILOT_TOKEN_FILE") or os.getenv("QP_COPILOT_TOKEN","").strip() or os.getenv("QP_COPILOT_AUTH")=="cli":
        names.add("copilot")
    return names


@asynccontextmanager
async def lifespan(api):
    state = api.state
    state.users = load(os.getenv("QP_USERS_FILE",".questpilot/users.json"))
    state.store = Store(os.getenv("QP_DATA_DIR",".questpilot/data"))
    state.limit = int(os.getenv("QP_DAILY_RUN_LIMIT","20"))
    if not 1 <= state.limit <= 1000:
        raise ValueError("Invalid QP_DAILY_RUN_LIMIT")
    origin = os.getenv("QP_PUBLIC_ORIGIN","").rstrip("/")
    if origin:
        parts = urlsplit(origin)
        if parts.path or parts.query or parts.fragment or parts.username or parts.password or not parts.hostname:
            raise ValueError("Invalid public origin")
        if parts.scheme!="https" and not local_target(origin):
            raise ValueError("Use HTTPS for non-local origins")
    state.origin = origin
    embedded = os.getenv("QP_EMBED_WORKER","1")
    if embedded not in {"0","1"}:
        raise ValueError("Invalid QP_EMBED_WORKER")
    task = None
    if embedded=="1":
        from worker import serve
        state.providers = configured_providers()
        task = asyncio.create_task(serve(state.store))
    else:
        state.providers = {"replay"} | set(os.getenv("QP_PROVIDERS","").split(","))
    try:
        yield
    finally:
        if task:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task


app = FastAPI(lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None)


@app.middleware("http")
async def perimeter(request,call_next):
    public = request.app.state.origin
    local = str(request.base_url).rstrip("/")
    if public:
        host_ok = request.headers.get("host","").lower()==urlsplit(public).netloc.lower()
    else:
        host_ok = bool(re.fullmatch(r"(127\.0\.0\.1|localhost|\[::1\])(:[0-9]{1,5})?",
                                    request.headers.get("host","").lower()))
    if not host_ok:
        return JSONResponse({"detail":"Invalid host"},400)
    if request.headers.get("sec-fetch-site") not in (None,"same-origin","none"):
        return JSONResponse({"detail":"Cross-site access denied"},403)
    if request.headers.get("origin") not in (None,public or local):
        return JSONResponse({"detail":"Origin mismatch"},403)
    if request.method not in {"GET","HEAD"} and request.headers.get("x-questpilot")!="1":
        return JSONResponse({"detail":"Missing request marker"},403)
    response = await call_next(request)
    response.headers.update({
        "Cache-Control":"no-store","X-Content-Type-Options":"nosniff",
        "Referrer-Policy":"no-referrer","X-Frame-Options":"DENY",
        "Content-Security-Policy":"default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'; object-src 'none'",
    })
    return response


@app.get("/health/live")
def live():
    return {"status":"alive"}


@app.get("/health/ready")
def ready(request: Request):
    if not request.app.state.store.ready():
        raise HTTPException(503,"No recent worker heartbeat")
    return {"status":"ready"}


@app.get("/",response_class=HTMLResponse)
def dashboard(user=Depends(principal)):
    return (ROOT/"dashboard.html").read_text(encoding="utf-8-sig")


@app.get("/assets/{asset}")
def asset(asset: Literal["dashboard.js","dashboard.css"],user=Depends(principal)):
    return FileResponse(ROOT/asset,media_type="text/javascript" if asset.endswith("js") else "text/css")


@app.get("/session")
def session(request: Request,user=Depends(principal)):
    return dict(name=user.name,tenant=user.tenant,role=user.role,
                guests=registry(user.tenant), comparisons=sorted(DETAILS.keys() & registry(user.tenant).keys()),
                providers=sorted(request.app.state.providers - {""}))


def public_run(job):
    # Keep server file paths out of exports. Evidence access is scoped per request.
    if "observation" in job:
        job["observation"].pop("evidence_path",None)
    for e in job["events"]:
        e.pop("replay_path",None)
        for k in ("screenshot","replay_screenshot"):
            if e.get(k):
                e[k]=True
    return job


@app.get("/patrols")
def history(request: Request,limit:int=Query(100,ge=1,le=100),offset:int=Query(0,ge=0),user=Depends(principal)):
    return [public_run(job) for job in request.app.state.store.history(user.tenant,limit,offset)]


@app.get("/audit")
def audit(request: Request,user=Depends(principal)):
    require(user,"admin")
    return request.app.state.store.audit(user.tenant)


def queue(request,user,origin,providers,variants,domain='store',compare=False):
    require(user,"operator")
    key = request.headers.get("idempotency-key","")
    if not re.fullmatch("[A-Za-z0-9_-]{12,100}",key):
        raise HTTPException(400,"Supply a unique Idempotency-Key of 12 to 100 characters")
    state = request.app.state
    if not set(providers)<=state.providers:
        raise HTTPException(409,"Requested provider is not configured")
    if not state.store.ready():
        raise HTTPException(503,"Worker unavailable")
    try:
        batch = state.store.submit(user,key,origin,providers,variants,state.limit,domain,compare)
    except Conflict as exc:
        raise HTTPException(409,str(exc)) from exc
    except Capacity as exc:
        raise HTTPException(429,str(exc)) from exc
    return {"batch":batch}


@app.post("/patrols",status_code=202)
def start(request: Request,user=Depends(principal)):
    require(user,"operator")
    origin = os.getenv("QP_ALLOWED_ORIGIN","")
    if not local_target(origin) or os.getenv("QP_TARGET_TENANT")!=user.tenant:
        raise HTTPException(403,"No authorised synthetic target for this tenant")
    provider = os.getenv("QP_PROVIDER","openai")
    if provider not in {"openai","copilot"}:
        raise HTTPException(409,"Invalid QP_PROVIDER")
    return queue(request,user,origin,[provider],[None])


@app.post("/guest/{site}",status_code=202)
def guest_patrol(request: Request, site: str, compare: bool=False, user=Depends(principal)):
    origin = registry(user.tenant).get(site)
    if not origin or (compare and site not in DETAILS):
        raise HTTPException(403, "Guest site unavailable")
    return queue(request,user,origin,["copilot"],[None],site,compare)


@app.post("/benchmark/{mode}",status_code=202)
def benchmark(request: Request,mode:Literal["copilot","openai","both","replay"],
              domain:Literal["store","banking","travel","healthcare","insurance"]="store",
              user=Depends(principal)):
    providers = ["openai","copilot"] if mode=="both" else [mode]
    return queue(request,user,ORIGIN,providers,[True,False],domain)


@app.post("/batches/{batch}/cancel",status_code=202)
def cancel(request: Request,batch:str,user=Depends(principal)):
    require(user,"operator")
    if not request.app.state.store.cancel(user,batch):
        raise HTTPException(404,"Unknown batch")
    return {"batch":batch}


@app.get("/evidence/{run_id}/{number}")
def screenshot(request: Request,run_id:str,number:int,replay:bool=False,user=Depends(principal)):
    store = request.app.state.store
    run = store.get(user.tenant,run_id)
    if not run:
        raise HTTPException(404,"No captured screenshot")
    folder = store.folder(user.tenant,run_id)
    for event in run["events"]:
        key = "replay_screenshot" if replay else "screenshot"
        if event.get("evidence")==number and event.get(key):
            try:
                path = checked_file(folder,event[key],event.get(key+"_sha256"))
            except FileNotFoundError:
                break
            except ValueError as exc:
                with store.db(True) as db:
                    store.log(db,user.tenant,user.name,"integrity_failure",run_id)
                raise HTTPException(409,"Evidence digest mismatch") from exc
            with store.db(True) as db:
                store.log(db,user.tenant,user.name,"read_"+key,run_id)
            return FileResponse(path,media_type="image/png")
    raise HTTPException(404,"No captured screenshot")


@app.get("/benchmark-summary")
def benchmark_summary(request: Request,user=Depends(principal)):
    root = request.app.state.store.root/"reports"/user.tenant
    path = root/"latest.json"
    if not path.is_file() or path.resolve()!=path:
        return JSONResponse(None)
    return FileResponse(path,media_type="application/json")
