"""Host-approved local sandbox profiles. Benchmarks retain their original limits."""
import os
from contextvars import ContextVar
from types import MappingProxyType

PROFILES = {
    "baseline": (12,40,100000,300),
    "quick": (25,60,50000,300),
    "standard": (100,250,150000,900),
    "deep": (300,750,400000,1800),
}
profile_context = ContextVar("patrol_profile", default="baseline")

def limits(name):
    if name not in PROFILES:
        raise ValueError("Unknown patrol profile")
    return MappingProxyType(dict(zip(("actions","tools","tokens","seconds"),PROFILES[name])))

def configured_profile(origin, fixture):
    if fixture is not None or origin != os.getenv("QP_ALLOWED_ORIGIN"):
        return "baseline"
    name = os.getenv("QP_LOCAL_PROFILE","baseline")
    limits(name)
    return name

def generic_local(origin):
    from policy import local_target
    return (os.getenv("QP_LOCAL_GENERIC") == "1" and local_target(origin)
            and origin == os.getenv("QP_ALLOWED_ORIGIN"))
