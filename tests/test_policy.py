from policy import allowed

def test_same_origin():
    assert allowed("https://example.com/shop","https://example.com")

def test_other_origin():
    assert not allowed("https://example.com.evil.test","https://example.com")
    assert not allowed("https://example.com:444","https://example.com")
    assert not allowed("file:///etc/passwd","https://example.com")
    assert not allowed("https://user@example.com","https://example.com")
