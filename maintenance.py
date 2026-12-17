"""Offline operations for a stopped pilot. No production network actions."""
import argparse
import json
from pathlib import Path
import re
import shutil
import time

from artifacts import check_run, digest
from storage import ACTIVE, Store


def stopped(root):
    root = Path(root).resolve()
    if not (root/"patrols.db").is_file():
        raise ValueError("Select a pilot data folder")
    store = Store(root)
    if store.ready():
        raise RuntimeError("Stop all workers before maintenance")
    with store.db() as db:
        if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise RuntimeError("SQLite integrity check failed")
        if db.execute("SELECT 1 FROM jobs WHERE status IN (?,?,?)",ACTIVE).fetchone():
            raise RuntimeError("Finish or cancel outstanding jobs first")
    return store


def verify(root):
    store = stopped(root)
    count = 0
    with store.db() as db:
        for row in db.execute("SELECT tenant,id,body FROM jobs"):
            count += check_run(json.loads(row["body"]),store.folder(row["tenant"],row["id"]))
    return count


def relocate(job, old, new):
    items = job.get("events",[])+[job.get("observation",{})]
    for obj in items:
        for k in ("screenshot","replay_screenshot","replay_path","evidence_path"):
            if obj.get(k):
                rel = Path(obj[k]).resolve().relative_to(old)
                obj[k] = (new/rel).as_posix()


def verify_snapshot(root):
    root = Path(root).resolve()
    manifest = json.loads((root/"snapshot.json").read_text(encoding="utf-8"))
    actual = {p.relative_to(root).as_posix():digest(p) for p in root.rglob("*")
              if p.is_file() and p != root/"snapshot.json"}
    if actual != manifest:
        raise ValueError("Snapshot mismatch")


def clone(root,dest):
    """Backup and restore both use a fresh directory. Validate before promotion."""
    source = stopped(root)
    verify(source.root)
    dest = Path(dest).resolve()
    if dest.is_relative_to(source.root) or dest.exists():
        raise ValueError("Destination must be a fresh, separate directory")
    dest.mkdir(mode=0o700,parents=True)
    target = Store(dest)
    with source.db() as src,target.db() as dst:
        src.backup(dst)
    with target.db(True) as db:
        for row in db.execute("SELECT tenant,id,body FROM jobs").fetchall():
            old = source.folder(row["tenant"],row["id"])
            new = target.folder(row["tenant"],row["id"])
            if old.exists():
                if old.resolve()!=old or any(p.resolve()!=p for p in old.rglob("*")):
                    raise ValueError("Refusing linked evidence")
                shutil.copytree(old,new)
            body = json.loads(row["body"])
            relocate(body,old,new)
            db.execute("UPDATE jobs SET body=? WHERE id=?",(json.dumps(body),row["id"]))
    count = verify(dest)
    files = {p.relative_to(dest).as_posix():digest(p) for p in dest.rglob("*")
             if p.is_file() and not p.name.endswith(("-wal","-shm"))}
    (dest/"snapshot.json").write_text(json.dumps(files,indent=2),encoding="utf-8")
    verify_snapshot(dest)
    return count


def expire(root,days,apply=False):
    if days < 1:
        raise ValueError("Retention must be at least one day")
    store = stopped(root)
    cutoff = time.time()-days*86400
    with store.db(True) as db:
        rows = db.execute("SELECT tenant,id FROM jobs WHERE ended<?",(cutoff,)).fetchall()
        if not apply:
            return len(rows)
        for row in rows:
            tenant,job = row["tenant"],row["id"]
            folder = store.folder(tenant,job)
            if (not re.fullmatch("[a-z][a-z0-9_-]{0,47}",tenant) or
                    not re.fullmatch("[0-9a-f]{32}",job) or folder.resolve()!=folder
                    or not folder.is_relative_to(store.root/"evidence")):
                raise ValueError("Invalid evidence path")
            if folder.exists():
                shutil.rmtree(folder)
            db.execute("DELETE FROM jobs WHERE id=? AND tenant=?",(job,tenant))
            store.log(db,tenant,"maintenance","retention_expired",job)
        db.execute("DELETE FROM requests WHERE created<? AND batch NOT IN (SELECT batch FROM jobs)",(cutoff,))
    return len(rows)


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("operation",choices=["verify","clone","expire","restore"])
    parser.add_argument("root",type=Path)
    parser.add_argument("--dest",type=Path)
    parser.add_argument("--days",type=int,default=30)
    parser.add_argument("--apply",action="store_true")
    args = parser.parse_args()
    if args.operation in {"clone","restore"}:
        if args.operation=="restore":
            verify_snapshot(args.root)
        if not args.dest:
            parser.error("Specify --dest")
        print("Verified artifacts",clone(args.root,args.dest))
    elif args.operation=="verify":
        print("Verified artifacts",verify(args.root))
    else:
        print("Expired" if args.apply else "Eligible",expire(args.root,args.days,args.apply))
