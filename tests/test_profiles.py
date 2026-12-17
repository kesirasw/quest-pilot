import pytest
from profiles import limits, configured_profile, generic_local, profile_context
from engine import Engine
from benchmark import ORIGIN

def test_profiles_preserve_benchmark(monkeypatch):
    monkeypatch.setenv("QP_ALLOWED_ORIGIN","http://127.0.0.1:3000")
    monkeypatch.setenv("QP_LOCAL_PROFILE","deep")
    assert configured_profile(ORIGIN,"fixture") == "baseline"
    assert configured_profile("http://127.0.0.1:3000",None) == "deep"
    assert configured_profile("https://example.com/",None) == "baseline"
    assert limits("baseline")["actions"] == 12
    with pytest.raises(ValueError):
        limits("unlimited")

def test_generic_local_opt_in(monkeypatch):
    origin = "http://127.0.0.1:3000"
    monkeypatch.setenv("QP_ALLOWED_ORIGIN",origin)
    monkeypatch.delenv("QP_LOCAL_GENERIC",raising=False)
    assert not generic_local(origin)
    monkeypatch.setenv("QP_LOCAL_GENERIC","1")
    assert generic_local(origin)
    assert not generic_local("http://127.0.0.1:3001")
    monkeypatch.setenv("QP_ALLOWED_ORIGIN","https://example.com/")
    assert not generic_local("https://example.com/")

def test_engine_profile_isolation(tmp_path,monkeypatch):
    monkeypatch.chdir(tmp_path)
    token = profile_context.set("standard")
    try:
        assert Engine(None,ORIGIN,[],True).limits["actions"] == 100
    finally:
        profile_context.reset(token)
    assert Engine(None,ORIGIN,[],True).limits["actions"] == 12

def test_new_controls():
    from browser_tools import operation
    assert operation(dict(tag="textarea",type="textarea",label="Notes")) == "fill"
    assert operation(dict(tag="input",type="date",label="Travel date")) == "fill"
    assert operation(dict(tag="input",type="password",label="Password")) is None
    assert operation(dict(tag="button",type="submit",form=True,label="Continue")) is None
