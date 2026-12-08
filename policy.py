from urllib.parse import urlsplit

def allowed(url: str, origin: str) -> bool:
    try:
        a, b = urlsplit(url), urlsplit(origin)
        return (a.scheme in ("http", "https") and not a.username and not a.password
                and bool(a.hostname) and (a.scheme, a.hostname, a.port) ==
                (b.scheme, b.hostname, b.port))
    except ValueError:
        return False
