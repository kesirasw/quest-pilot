"""Pilot identities. Store high-entropy key digests outside the repository."""
import argparse
from dataclasses import dataclass
import hashlib
import hmac
import json
from pathlib import Path
import re
import secrets
import sys

from fastapi import HTTPException, Request
from fastapi.security import HTTPBasic

NAME = re.compile(r"[a-z][a-z0-9_-]{0,47}")
ROLES = ("viewer","operator","admin")
basic = HTTPBasic(auto_error=False)


@dataclass(frozen=True)
class User:
    name: str
    tenant: str
    role: str


def load(path):
    records = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if not isinstance(records,dict) or not records:
        raise ValueError("No configured identities")
    for name, record in records.items():
        if not (NAME.fullmatch(name) and NAME.fullmatch(record["tenant"])
                and record["role"] in ROLES and re.fullmatch("[0-9a-f]{64}",record["digest"])):
            raise ValueError("Invalid identity record")
    return records


async def principal(request: Request):
    credentials = await basic(request)
    name = credentials.username if credentials else ""
    record = request.app.state.users.get(name)
    digest = hashlib.sha256((credentials.password if credentials else "").encode()).hexdigest()
    if not hmac.compare_digest(digest,record["digest"] if record else "0"*64) or not record:
        raise HTTPException(401,"Sign in required",headers={"WWW-Authenticate":'Basic realm="QuestPilot"'})
    return User(name,record["tenant"],record["role"])


def require(user,role):
    if ROLES.index(user.role)<ROLES.index(role):
        raise HTTPException(403,"Insufficient role")


def provision(path, name, tenant, role, key_file):
    if key_file.resolve() == path.resolve():
        raise ValueError('Identity registry and private key paths must differ')
    if key_file.resolve().is_relative_to(Path.cwd().resolve()) and not key_file.resolve().is_relative_to((Path.cwd()/".questpilot").resolve()):
        raise ValueError("Place the private key under .questpilot or outside the project")
    if not NAME.fullmatch(name) or not NAME.fullmatch(tenant) or role not in ROLES:
        raise ValueError("Use lowercase identifiers and a supported role")
    users = load(path) if path.exists() else {}
    if name in users:
        raise ValueError("Account already exists")
    secret = secrets.token_urlsafe(32)
    users[name] = dict(tenant=tenant,role=role,digest=hashlib.sha256(secret.encode()).hexdigest())
    path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    with key_file.open("x",encoding="ascii") as output:
        key_file.chmod(0o600)
        output.write(secret)
    temp = path.with_suffix(".new")
    with temp.open("x",encoding="utf-8") as output:
        temp.chmod(0o600)
        json.dump(users,output)
    temp.replace(path)


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("name")
    parser.add_argument("tenant")
    parser.add_argument("role",choices=ROLES)
    parser.add_argument("--users",type=Path,default=Path(".questpilot/users.json"))
    parser.add_argument("--key-file",type=Path,required=True)
    args = parser.parse_args()
    provision(args.users,args.name,args.tenant,args.role,args.key_file)
    print("Created identity. Transfer the key file privately and restart the API.",file=sys.stderr)
