import asyncio
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest

from artifacts import digest
from access import User, provision
from app import app
from benchmark import ORIGIN
from storage import Store, Capacity, Conflict
import worker

ALICE = User("alice","alpha","admin")
BOB = User("bob","beta","operator")


def enqueue(store,user=ALICE,key="first",limit=10):
    return store.submit(user,key,ORIGIN,["replay"],[True,False],limit)


def test_atomic_retry_quota_and_recovery(tmp_path):
    store = Store(tmp_path)
    with ThreadPoolExecutor(max_workers=6) as pool:
        ids = list(pool.map(lambda _: enqueue(store),range(12)))
    assert len(set(ids))==1 and len(store.history("alpha"))==2
    with pytest.raises(Conflict):
        store.submit(ALICE,"first",ORIGIN,["copilot"],[True],10)
    with pytest.raises(Conflict):
        store.submit(ALICE,"first",ORIGIN,["replay"],[True,False],10,"travel")
    with pytest.raises(Capacity):
        enqueue(store,key="second",limit=2)
    enqueue(store,BOB)
    tenant, first, _ = store.claim("one")
    other, second, _ = store.claim("two")
    assert tenant!=other and not store.claim("three")
    with store.db(True) as conn:
        conn.execute("UPDATE jobs SET expires=0 WHERE id=?",(first["id"],))
    reopened = Store(tmp_path)
    assert reopened.claim("three")[1]["id"] != first["id"]
    assert reopened.save("one",first,True)=="lost"
    assert reopened.get(tenant,first["id"])["error"]=="WorkerInterrupted"
    assert reopened.get(other,first["id"]) is None


def test_cancel_queued_and_running(tmp_path,monkeypatch):
    store = Store(tmp_path)
    batch = enqueue(store)
    started = asyncio.Event()
    stopped = asyncio.Event()

    async def fake(*args,domain):
        assert domain=='store'
        started.set()
        try:
            await asyncio.sleep(30)
        finally:
            stopped.set()

    async def check():
        monkeypatch.setattr(worker,"patrol",fake)
        t = asyncio.create_task(worker.process(store,"one",store.claim("one")))
        await asyncio.wait_for(started.wait(),3)
        assert not store.cancel(BOB,batch)
        assert store.cancel(ALICE,batch)
        await asyncio.wait_for(t,5)
        assert stopped.is_set()
        assert all(j["status"]=="cancelled" for j in store.history("alpha"))

    asyncio.run(check())


def test_auth_scope_and_evidence(tmp_path,monkeypatch):
    users = tmp_path/"users.json"
    auth = {}
    for u in (ALICE,BOB,User("view","alpha","viewer")):
        key = tmp_path/(u.name+".key")
        provision(users,u.name,u.tenant,u.role,key)
        auth[u.name] = (u.name,key.read_text())
    monkeypatch.setenv("QP_USERS_FILE",str(users))
    monkeypatch.setenv("QP_DATA_DIR",str(tmp_path/"data"))
    monkeypatch.setenv("QP_EMBED_WORKER","0")
    monkeypatch.delenv("QP_PUBLIC_ORIGIN",raising=False)

    async def check():
        async with app.router.lifespan_context(app):
            store = app.state.store
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                         base_url="http://localhost") as client:
                assert (await client.get("/health/ready")).status_code==503
                summary=store.root/"reports"/"alpha"
                summary.mkdir(parents=True)
                (summary/"latest.json").write_text('{"batch":"private"}')
                assert (await client.get("/benchmark-summary",auth=auth["alice"])).json()["batch"]=="private"
                assert (await client.get("/benchmark-summary",auth=auth["bob"])).json() is None
                store.claim("test")
                assert (await client.get("/health/ready")).status_code==200
                for endpoint in ("/","/patrols","/session","/audit","/evidence/no/1"):
                    assert (await client.get(endpoint)).status_code==401
                request = "/benchmark/replay"
                hdr = {"x-questpilot":"1","idempotency-key":"0123456789ab"}
                assert (await client.post(request,auth=auth["view"],headers=hdr)).status_code==403
                assert (await client.post(request,auth=auth["alice"])).status_code==403
                assert (await client.post(request,auth=auth["alice"],headers={
                    **hdr,"origin":"https://elsewhere.invalid"})).status_code==403
                resp = await client.post(request,auth=auth["alice"],headers=hdr)
                assert resp.status_code==202,resp.text
                batch = resp.json()["batch"]
                assert (await client.post(request,auth=auth["alice"],headers=hdr)).json()["batch"]==batch
                assert (await client.post(f"/batches/{batch}/cancel",auth=auth["bob"],headers=hdr)).status_code==404
                tenant,job,_ = store.claim("test")
                path = store.folder(tenant,job["id"])/"1.png"
                path.parent.mkdir(parents=True)
                path.write_bytes(b"test")
                job.update(events=[dict(evidence=1,screenshot=str(path),screenshot_sha256=digest(path))],status="completed")
                store.save("test",job,True)
                url = f"/evidence/{job['id']}/1"
                assert (await client.get(url,auth=auth["bob"])).status_code==404
                assert (await client.get(url,auth=auth["view"])).content==b"test"
                assert (await client.get("/patrols",auth=auth["bob"])).json()==[]
                assert str(path) not in (await client.get("/patrols",auth=auth["alice"])).text
                assert (await client.get("/audit",auth=auth["view"])).status_code==403
                log = (await client.get("/audit",auth=auth["alice"])).json()
                assert log[0]["action"]=="read_screenshot"
                assert auth["alice"][1] not in str(log)
                path.write_bytes(b"corrupt")
                assert (await client.get(url,auth=auth["alice"])).status_code==409

    asyncio.run(check())


def test_backup_restore_and_retention(tmp_path):
    from maintenance import clone, expire, verify, verify_snapshot
    store = Store(tmp_path/"source")
    batch=enqueue(store)
    tenant,job,_=store.claim("worker")
    folder=store.folder(tenant,job["id"])
    folder.mkdir(parents=True)
    image=folder/"1.png"
    image.write_bytes(b"synthetic")
    job.update(status="completed",events=[dict(screenshot=str(image),screenshot_sha256=digest(image))])
    store.save("worker",job,True)
    store.cancel(ALICE,batch)
    with pytest.raises(RuntimeError):
        verify(store.root)
    with store.db(True) as db:
        db.execute("DELETE FROM workers")
        db.execute("UPDATE jobs SET ended=0")
    backup=tmp_path/"backup"
    assert clone(store.root,backup)==1
    verify_snapshot(backup)
    restored=tmp_path/"restored"
    assert clone(backup,restored)==1
    assert verify(restored)==1
    assert expire(restored,30)==2
    assert verify(restored)==1
    assert expire(restored,30,apply=True)==2
    assert verify(restored)==0 and image.is_file()
    (backup/"unexpected").write_bytes(b"x")
    with pytest.raises(ValueError):
        verify_snapshot(backup)
