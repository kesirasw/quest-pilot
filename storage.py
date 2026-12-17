"""Single-host transactional job store. Every user query is scoped by tenant."""
from contextlib import contextmanager
import json
from pathlib import Path
import random
import re
import sqlite3
import time
import uuid


class Conflict(Exception):
    pass


class Capacity(Exception):
    pass


ACTIVE = ("queued", "running", "cancelling")
LEASE = 45


class Store:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.path = self.root / "patrols.db"
        with self.db() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS jobs(
                  id TEXT PRIMARY KEY, tenant TEXT NOT NULL, batch TEXT NOT NULL,
                  actor TEXT NOT NULL, created REAL NOT NULL, ended REAL,
                  provider TEXT NOT NULL, origin TEXT NOT NULL, variant INTEGER,
                  status TEXT NOT NULL, owner TEXT, expires REAL, body TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS by_tenant ON jobs(tenant,created);
                CREATE INDEX IF NOT EXISTS by_state ON jobs(status,created);
                CREATE TABLE IF NOT EXISTS requests(
                  tenant TEXT, actor TEXT, token TEXT, signature TEXT, batch TEXT, created REAL,
                  PRIMARY KEY(tenant,actor,token));
                CREATE TABLE IF NOT EXISTS audit(
                  seq INTEGER PRIMARY KEY, tenant TEXT, actor TEXT, action TEXT,
                  target TEXT, at REAL);
                CREATE INDEX IF NOT EXISTS audit_scope ON audit(tenant,seq);
                CREATE TABLE IF NOT EXISTS workers(id TEXT PRIMARY KEY, heartbeat REAL);
            """)

    @contextmanager
    def db(self, write=False):
        conn = sqlite3.connect(self.path, timeout=5)
        conn.row_factory = sqlite3.Row
        try:
            if write:
                conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.commit()
        finally:
            conn.close()

    @staticmethod
    def log(db, tenant, actor, action, target):
        db.execute("INSERT INTO audit(tenant,actor,action,target,at) VALUES(?,?,?,?,?)",
                   (tenant, actor, action, target, time.time()))

    def audit(self, tenant):
        with self.db() as db:
            return [dict(row) for row in db.execute(
                "SELECT seq,actor,action,target,at FROM audit WHERE tenant=? ORDER BY seq DESC LIMIT 250",
                (tenant,))]

    def submit(self, user, key, origin, providers, variants, daily_limit, domain='store', compare=False):
        tenant, actor = user.tenant, user.name
        signature = json.dumps([origin,providers,variants] + ([] if domain=='store' else [domain]) + (['compare'] if compare else []))
        now = time.time()
        with self.db(True) as db:
            prev = db.execute("SELECT * FROM requests WHERE tenant=? AND actor=? AND token=?",
                              (tenant, actor, key)).fetchone()
            if prev:
                if prev["signature"] != signature:
                    raise Conflict("Idempotency key already used for another request")
                return prev["batch"]
            count = db.execute("SELECT COUNT(*) FROM jobs WHERE tenant=? AND created>?",
                               (tenant, now-86400)).fetchone()[0]
            if count + len(providers)*len(variants) > daily_limit:
                raise Capacity("Rolling 24-hour run limit reached")
            if db.execute("SELECT 1 FROM jobs WHERE tenant=? AND status IN (?,?,?)",
                          (tenant,*ACTIVE)).fetchone():
                raise Conflict("A batch is already active")
            batch = uuid.uuid4().hex
            db.execute("INSERT INTO requests VALUES(?,?,?,?,?,?)",
                       (tenant,actor,key,signature,batch,now))
            pairs = [(p,v) for p in providers for v in variants]
            random.SystemRandom().shuffle(pairs)
            for provider, variant in pairs:
                job = dict(id=uuid.uuid4().hex,batch=batch,provider=provider,
                           origin=origin,domain=domain if variants!=[None] or domain!="store" else "external",status="queued",events=[],created=now)
                if compare:
                    job["compare"] = True
                db.execute("""INSERT INTO jobs(id,tenant,batch,actor,created,provider,origin,variant,status,body)
                              VALUES(?,?,?,?,?,?,?,?,?,?)""",
                           (job["id"],tenant,batch,actor,now,provider,origin,variant,"queued",json.dumps(job)))
            self.log(db,tenant,actor,"submit",batch)
            return batch

    def history(self, tenant, limit=100, offset=0):
        with self.db() as db:
            rows = db.execute("""SELECT body FROM jobs WHERE tenant=?
                                 ORDER BY created DESC,rowid DESC LIMIT ? OFFSET ?""",
                              (tenant,limit,offset)).fetchall()
        return [json.loads(row["body"]) for row in reversed(rows)]

    def get(self, tenant, job_id):
        with self.db() as db:
            row = db.execute("SELECT body FROM jobs WHERE tenant=? AND id=?", (tenant,job_id)).fetchone()
            return json.loads(row["body"]) if row else None

    def cancel(self, user, batch):
        with self.db(True) as db:
            rows = db.execute("SELECT * FROM jobs WHERE tenant=? AND batch=?",
                              (user.tenant,batch)).fetchall()
            if not rows:
                return False
            for row in rows:
                if row["status"] not in ACTIVE:
                    continue
                job = json.loads(row["body"])
                status = "cancelled" if row["status"]=="queued" else "cancelling"
                job.update(status=status,classification="operator_cancelled")
                db.execute("UPDATE jobs SET status=?,ended=?,body=? WHERE id=?",
                           (status,time.time() if status=="cancelled" else None,json.dumps(job),row["id"]))
            self.log(db,user.tenant,user.name,"cancel",batch)
            return True

    def ready(self):
        with self.db() as db:
            return bool(db.execute("SELECT 1 FROM workers WHERE heartbeat>?",(time.time()-LEASE,)).fetchone())

    def claim(self, worker):
        now = time.time()
        with self.db(True) as db:
            db.execute("DELETE FROM workers WHERE heartbeat<?",(now-LEASE,))
            db.execute("INSERT OR REPLACE INTO workers VALUES(?,?)",(worker,now))
            for row in db.execute("SELECT * FROM jobs WHERE expires<? AND owner IS NOT NULL",(now,)).fetchall():
                job = json.loads(row["body"])
                if row["status"]=="cancelling":
                    job.update(status="cancelled",classification="operator_cancelled")
                else:
                    job.update(status="failed",classification="infrastructure_failure",error="WorkerInterrupted")
                db.execute("UPDATE jobs SET status=?,body=?,ended=?,owner=NULL WHERE id=?",
                           (job["status"],json.dumps(job),now,row["id"]))
                self.log(db,row["tenant"],worker,"lease_expired",row["id"])
            row = db.execute("""SELECT * FROM jobs j WHERE status='queued'
                                AND NOT EXISTS (SELECT 1 FROM jobs a WHERE a.tenant=j.tenant
                                  AND a.status IN ('running','cancelling'))
                                ORDER BY created,rowid LIMIT 1""").fetchone()
            if not row:
                return None
            job = json.loads(row["body"])
            job.update(status="running",started=now)
            db.execute("UPDATE jobs SET status='running',body=?,owner=?,expires=? WHERE id=?",
                       (json.dumps(job),worker,now+LEASE,row["id"]))
            self.log(db,row["tenant"],worker,"claim",row["id"])
            return row["tenant"],job,row["variant"]

    def save(self, worker, job, final=False):
        now = time.time()
        with self.db(True) as db:
            row = db.execute("SELECT tenant,status FROM jobs WHERE id=? AND owner=? AND expires>=?",
                             (job["id"],worker,now)).fetchone()
            if not row:
                return "lost"
            if row["status"]=="cancelling":
                if not final:
                    return "cancel"
                job.update(status="cancelled",classification="operator_cancelled",goal_achieved=False)
                job.pop("score",None)
            status = job["status"] if final else "running"
            db.execute("UPDATE workers SET heartbeat=? WHERE id=?",(now,worker))
            db.execute("""UPDATE jobs SET body=?,status=?,owner=?,expires=?,ended=? WHERE id=?""",
                       (json.dumps(job),status,None if final else worker,None if final else now+LEASE,
                        now if final else None,job["id"]))
            if final:
                self.log(db,row["tenant"],worker,status,job["id"])
            return "ok"

    def folder(self, tenant, job_id):
        if not re.fullmatch("[a-z][a-z0-9_-]{0,47}",tenant) or not re.fullmatch("[0-9a-f]{32}",job_id):
            raise ValueError("Invalid scope")
        return self.root/"evidence"/tenant/job_id
