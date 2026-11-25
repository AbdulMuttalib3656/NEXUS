from app.limiter import SlidingWindowRateLimiter

def test_hidden_exact_boundary():
    lim = SlidingWindowRateLimiter(limit=1, window_seconds=10.0)
    assert lim.allow("user", 1.0) is True
    assert lim.allow("user", 1.0001) is False

def test_hidden_reset_functionality():
    lim = SlidingWindowRateLimiter(limit=1, window_seconds=10.0)
    assert lim.allow("user", 1.0) is True
    assert lim.allow("user", 2.0) is False
    lim.reset("user")
    assert lim.allow("user", 2.0) is True
