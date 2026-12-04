"""Security invariant, secret-redaction, and static architecture safety tests."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest

from app.monitoring.logging import JsonLogFormatter, SecretRedactionFilter, redact_sensitive_text

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


@pytest.mark.safety
def test_log_redaction_strips_secrets_tokens_and_keys() -> None:
    secret_val = "pat_TOP_SECRET_DERIV_TOKEN_999111"
    otp_secret = "otp_secret_value_abc987"
    raw_msg = (
        f"Failed auth with deriv_demo_token={secret_val}, "
        f"Authorization: Bearer {secret_val}, "
        f"url=wss://api.derivws.com/trading/v1/options/ws/demo?otp={otp_secret} "
        "and api_key='ABC123SECRET'"
    )
    redacted = redact_sensitive_text(raw_msg)
    assert secret_val not in redacted
    assert otp_secret not in redacted
    assert "ABC123SECRET" not in redacted
    assert "***REDACTED***" in redacted

    record = logging.LogRecord(
        name="security.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="Connecting broker with token=%s",
        args=(f"token={secret_val}",),
        exc_info=None,
    )
    record.api_token = secret_val
    record.otp = otp_secret
    flt = SecretRedactionFilter()
    assert flt.filter(record) is True

    formatted = JsonLogFormatter().format(record)
    parsed = json.loads(formatted)
    assert secret_val not in formatted
    assert otp_secret not in formatted
    assert parsed["context"]["api_token"] == "***REDACTED***"
    assert parsed["context"]["otp"] == "***REDACTED***"


@pytest.mark.safety
def test_api_routes_contain_zero_live_trading_endpoints_and_dashboard_remains_thin() -> None:
    server_src = (PROJECT_ROOT / "app" / "api" / "server.py").read_text(encoding="utf-8").lower()
    forbidden_route_fragments = (
        "enable-live-trading",
        "allow_live_trading = true",
        "live_mode",
        "real_money",
    )
    for fragment in forbidden_route_fragments:
        assert fragment not in server_src, f"Forbidden live-trading fragment '{fragment}' found in API server"

    dashboard_dir = PROJECT_ROOT / "app" / "dashboard"
    for py_file in dashboard_dir.glob("*.py"):
        src = py_file.read_text(encoding="utf-8")
        assert "app.brokers" not in src, f"Dashboard module {py_file.name} must not import broker adapters"
        assert "CredentialCipher" not in src, f"Dashboard module {py_file.name} must not handle encryption keys"
        assert "app_encryption_key" not in src


@pytest.mark.safety
def test_deriv_transport_forbids_non_tls_endpoints() -> None:
    transport_src = (PROJECT_ROOT / "app" / "brokers" / "deriv" / "transport.py").read_text(
        encoding="utf-8"
    )
    assert 'parsed.scheme.lower() != "wss"' in transport_src
    assert "ALLOWED_DERIV_HOSTS" in transport_src
