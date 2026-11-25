from app.auth import verify_api_key, hash_password, check_credentials

def test_hidden_header_precedence():
    ok, user, h = verify_api_key("key_alpha", "key_beta")
    assert ok is True
    assert user == "user_1"
    assert "Deprecation" not in h

def test_hidden_invalid_key():
    ok, user, h = verify_api_key("invalid_key", None)
    assert ok is False
    assert user is None

def test_hidden_hash_consistency():
    h1 = hash_password("pass123")
    h2 = hash_password("pass123")
    assert h1 == h2
    assert len(h1) == 64
