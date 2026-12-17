"""Hash and validate managed evidence independently of the public export."""
import hashlib
import hmac
from pathlib import Path


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def checked_file(folder,path,expected):
    folder = Path(folder)
    candidate = Path(path).resolve()
    if not candidate.is_relative_to(folder) or not candidate.is_file() or candidate.suffix!=".png":
        raise FileNotFoundError
    if not expected or not hmac.compare_digest(digest(candidate),expected):
        raise ValueError("Evidence integrity check failed")
    return candidate


def check_run(run,folder):
    count = 0
    for event in run["events"]:
        for key in ("screenshot","replay_screenshot"):
            if event.get(key):
                checked_file(folder,event[key],event.get(key+"_sha256"))
                count += 1
    return count
