from browser_tools import operation

def test_controls():
    assert operation({"tag":"input","type":"text"})=="fill"
    assert operation({"tag":"select","type":"select-one"})=="select"
    assert operation({"tag":"button","type":"button"})=="click"

def test_excluded_controls():
    for tag,t in [("input","password"),("input","file"),("button","submit"),("input","submit")]:
        assert operation({"tag":tag,"type":t}) is None
