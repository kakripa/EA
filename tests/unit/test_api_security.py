"""Unit tests for Phase 7 API security utilities (signed tokens, rate limit, Origin checks)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.api.security import (
    SignedTokenService,
    SlidingWindowRateLimiter,
    is_allowed_localhost_origin,
)
from app.core.exceptions import SecurityError


@pytest.mark.unit
def test_signed_token_issue_verify_expire_and_revoke() -> None:
    svc = SignedTokenService(secret_key="0123456789abcdef0123456789abcdef", ttl_minutes=10)
    t0 = datetime.now(timezone.utc)
    token = svc.issue_token(username="Alice", role="admin", now=t0)

    op = svc.verify_token(token, now=t0 + timedelta(minutes=2))
    assert op.username == "alice"
    assert op.role == "admin"

    # Tampered signature rejected
    tampered = token[:-4] + ("aaaa" if not token.endswith("aaaa") else "bbbb")
    with pytest.raises(SecurityError):
        svc.verify_token(tampered, now=t0)

    # Expired token rejected
    with pytest.raises(SecurityError):
        svc.verify_token(token, now=t0 + timedelta(minutes=11))

    # Revoked token rejected
    svc.revoke_token(token, now=t0)
    with pytest.raises(SecurityError):
        svc.verify_token(token, now=t0)


@pytest.mark.unit
def test_sliding_window_rate_limiter_and_origin_validation() -> None:
    limiter = SlidingWindowRateLimiter(max_requests=3, window_seconds=60)
    t0 = datetime(2026, 5, 1, 12, 0, tzinfo=timezone.utc)
    assert limiter.check("127.0.0.1", now=t0) is True
    assert limiter.check("127.0.0.1", now=t0 + timedelta(seconds=1)) is True
    assert limiter.check("127.0.0.1", now=t0 + timedelta(seconds=2)) is True
    assert limiter.check("127.0.0.1", now=t0 + timedelta(seconds=3)) is False
    assert limiter.check("127.0.0.1", now=t0 + timedelta(seconds=62)) is True

    assert is_allowed_localhost_origin("http://127.0.0.1:8501") is True
    assert is_allowed_localhost_origin("http://localhost:8501") is True
    assert is_allowed_localhost_origin("https://attacker.example.com") is False
