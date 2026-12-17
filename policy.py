from urllib.parse import urlsplit


def allowed(url: str, origin: str) -> bool:
    try:
        if any(ord(c)<32 or c=="\\" for c in url+origin):
            return False
        a,b = urlsplit(url),urlsplit(origin)
        return (a.scheme in ("http","https") and a.username is None and a.password is None
                and b.username is None and b.password is None and bool(a.hostname)
                and (a.scheme,a.hostname,a.port)==(b.scheme,b.hostname,b.port))
    except ValueError:
        return False


def local_target(url):
    if not allowed(url,url):
        return False
    parts = urlsplit(url)
    return (parts.hostname in {"127.0.0.1","localhost","::1"} and not parts.query
            and not parts.fragment and parts.path in ("","/"))
