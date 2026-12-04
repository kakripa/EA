"""Operational readiness and security verification script for Universal Binary Options EA.

Run inside activated `.venv` on Windows 10:
    python scripts/verify_readiness.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def run_readiness_checks() -> dict[str, object]:
    """Execute non-destructive operational & security readiness checks without printing secrets."""
    from app.brokers.deriv import (
        validate_deriv_app_id,
        validate_deriv_demo_ws_url,
        validate_deriv_rest_base_url,
        validate_pat_format,
    )
    from app.config import get_settings
    from app.core.security import CredentialCipher
    from app.database.connection import DatabaseManager
    from app.risk.safety_gate import DemoSafetyGate

    settings = get_settings()
    safety_gate = DemoSafetyGate(settings)
    safety_gate.verify_environment_demo_mode()

    enc_key = settings.app_encryption_key.get_secret_value().strip()
    enc_ok = False
    if enc_key and "REPLACE_WITH" not in enc_key:
        try:
            CredentialCipher(enc_key)
            enc_ok = True
        except Exception:
            enc_ok = False

    session_secret = settings.session_secret_key.get_secret_value().strip()
    session_ok = bool(session_secret and "REPLACE_WITH" not in session_secret and len(session_secret) >= 16)

    app_id_raw = settings.deriv_app_id.strip()
    app_id_ok = False
    if app_id_raw:
        try:
            validate_deriv_app_id(app_id_raw)
            app_id_ok = True
        except Exception:
            app_id_ok = False

    pat_raw = settings.deriv_demo_token.get_secret_value().strip()
    pat_format_ok = False
    if pat_raw:
        try:
            validate_pat_format(pat_raw)
            pat_format_ok = True
        except Exception:
            pat_format_ok = False

    deriv_endpoints_demo_only = False
    try:
        validate_deriv_rest_base_url(settings.deriv_api_base_url)
        validate_deriv_demo_ws_url(settings.deriv_ws_url, require_otp=False, allow_public=False)
        safety_gate.verify_endpoint_is_demo(settings.deriv_ws_url)
        deriv_endpoints_demo_only = True
    except Exception:
        deriv_endpoints_demo_only = False

    db = DatabaseManager(settings.database_url)
    try:
        db.initialize_schema()
        db_ok = db.health_check()
    finally:
        db.dispose()

    localhost_bound = settings.api_host in ("127.0.0.1", "localhost")
    martingale_disabled = not (
        settings.martingale_enabled
        or settings.grid_trading_enabled
        or settings.stake_doubling_enabled
        or settings.auto_restart_after_daily_loss
    )

    all_passed = bool(
        settings.demo_mode
        and not settings.allow_live_trading
        and martingale_disabled
        and localhost_bound
        and deriv_endpoints_demo_only
        and db_ok
        and enc_ok
        and session_ok
    )

    return {
        "demo_mode_locked": settings.demo_mode and not settings.allow_live_trading,
        "prohibited_recovery_disabled": martingale_disabled,
        "localhost_api_binding": localhost_bound,
        "deriv_endpoints_demo_only": deriv_endpoints_demo_only,
        "database_healthy": db_ok,
        "encryption_key_configured": enc_ok,
        "session_secret_configured": session_ok,
        "deriv_app_id_configured": app_id_ok,
        "deriv_pat_format_valid": pat_format_ok,
        "ready_for_demo_testing": all_passed,
    }


def main() -> int:
    try:
        report = run_readiness_checks()
    except Exception as exc:
        print(f"ERROR: Readiness verification failed: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(report, indent=2))
    return 0 if report["ready_for_demo_testing"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
