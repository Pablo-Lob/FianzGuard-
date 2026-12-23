from __future__ import annotations

from app.ratelimit import SlidingWindowLimiter


def test_window_slides_and_reports_retry_after():
    now = [0.0]
    limiter = SlidingWindowLimiter(2, 10, clock=lambda: now[0])
    assert limiter.retry_after("k") == 0
    limiter.record("k")
    now[0] = 3
    limiter.record("k")
    assert limiter.retry_after("k") == 7
    now[0] = 10
    assert limiter.retry_after("k") == 0


def test_reset_and_independent_keys():
    limiter = SlidingWindowLimiter(1, 60)
    limiter.record("a")
    assert limiter.retry_after("a") > 0
    assert limiter.retry_after("b") == 0
    limiter.reset("a")
    assert limiter.retry_after("a") == 0


def test_stale_keys_are_purged_at_capacity(monkeypatch):
    monkeypatch.setattr("app.ratelimit.MAX_KEYS", 3)
    now = [0.0]
    limiter = SlidingWindowLimiter(5, 10, clock=lambda: now[0])
    for key in "abc":
        limiter.record(key)
    now[0] = 20
    limiter.record("d")
    assert set(limiter._hits) == {"d"}


def test_public_verification_is_rate_limited(client, app):
    app.state.verify_limiter.limit = 3
    codes = [client.get("/api/public/verify/no-existe").status_code for _ in range(5)]
    assert codes[:3] == [404, 404, 404]
    assert codes[3:] == [429, 429]
    assert client.get("/api/health").status_code == 200
