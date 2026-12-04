"""Critical fail-closed safety tests for Deriv REST PAT + OTP DEMO verification."""

from __future__ import annotations

import asyncio
from decimal import Decimal
from typing import Any

import pytest

from app.brokers.base_adapter import TradeDirection, TradeRequest
from app.brokers.deriv import (
    DerivDemoAdapter,
    DerivRestAuthenticator,
    validate_deriv_demo_ws_url,
)
from app.core.exceptions import DemoVerificationError, SafetyGateViolation, SecurityError
from app.risk.safety_gate import DemoSafetyGate


class StaticRestTransport:
    """Minimal simulated REST transport returning caller-supplied status/payloads."""

    def __init__(self, routes: dict[tuple[str, str], tuple[int, dict[str, Any]]]) -> None:
        self._routes = routes

    @property
    def base_url(self) -> str:
        return "https://api.derivws.com"

    async def request(
        self,
        method: str,
        path: str,
        *,
        headers: dict[str, str],
        json_body: dict[str, Any] | None = None,
        timeout: float = 15.0,
    ) -> tuple[int, dict[str, Any]]:
        del headers, json_body, timeout
        return self._routes.get((method, path), (404, {}))


class StaticWsTransport:
    """Minimal simulated WS transport."""

    def __init__(self) -> None:
        self._connected = True

    @property
    def is_connected(self) -> bool:
        return self._connected

    @property
    def endpoint_url(self) -> str:
        return "wss://api.derivws.com/trading/v1/options/ws/demo"

    async def connect(self) -> None:
        self._connected = True

    async def close(self) -> None:
        self._connected = False

    async def request(self, payload: dict[str, Any], *, timeout: float = 15.0) -> dict[str, Any]:
        del payload, timeout
        return {}


@pytest.mark.safety
@pytest.mark.parametrize(
    "bad_accounts",
    [
        [{"account_id": "CR1234567", "account_type": "real", "currency": "USD", "balance": 500.0}],
        [{"account_id": "CR1234567", "account_type": "demo", "currency": "USD", "balance": 500.0}],
        [{"account_id": "MF998877", "account_type": "demo", "currency": "EUR", "balance": 500.0}],
        [{"account_id": "MLT112233", "account_type": "demo", "currency": "EUR", "balance": 500.0}],
        [{"account_id": "VRW90001234", "account_type": "demo", "currency": "USD", "balance": 500.0}],
        [{"account_id": "DOT90001234", "account_type": "real", "currency": "USD", "balance": 500.0}],
        [{"account_type": "demo", "currency": "USD", "balance": 500.0}],
        [],
    ],
)
def test_deriv_rest_authenticator_fails_closed_on_real_or_unverified_accounts(
    bad_accounts: list[dict[str, Any]],
) -> None:
    rest = StaticRestTransport(
        {("GET", "/trading/v1/options/accounts"): (200, {"data": bad_accounts})}
    )
    with pytest.raises(DemoVerificationError):
        asyncio.run(
            DerivRestAuthenticator.verify_demo_account(
                rest,
                app_id="358ddi4u4kOf9fSoCqAAQ",
                api_token="pat_valid_secret_token_value_123456",
            )
        )


@pytest.mark.safety
def test_deriv_rejects_real_websocket_endpoint_from_otp_and_safety_gate() -> None:
    rest = StaticRestTransport(
        {
            ("GET", "/trading/v1/options/accounts"): (
                200,
                {
                    "data": [
                        {
                            "account_id": "DOT90001111",
                            "account_type": "demo",
                            "currency": "USD",
                            "balance": 10000.00,
                        }
                    ]
                },
            ),
            ("POST", "/trading/v1/options/accounts/DOT90001111/otp"): (
                200,
                {"data": {"url": "wss://api.derivws.com/trading/v1/options/ws/real?otp=secret"}},
            ),
        }
    )

    async def scenario() -> None:
        account = await DerivRestAuthenticator.verify_demo_account(
            rest,
            app_id="358ddi4u4kOf9fSoCqAAQ",
            api_token="pat_valid_secret_token_value_123456",
        )
        with pytest.raises(SafetyGateViolation):
            await DerivRestAuthenticator.request_demo_websocket_otp_url(
                rest,
                app_id="358ddi4u4kOf9fSoCqAAQ",
                api_token="pat_valid_secret_token_value_123456",
                verified_account=account,
            )

    asyncio.run(scenario())

    class _Cfg:
        demo_mode = True
        allow_live_trading = False

    gate = DemoSafetyGate(_Cfg())  # type: ignore[arg-type]
    with pytest.raises(SafetyGateViolation):
        gate.verify_endpoint_is_demo("wss://api.derivws.com/trading/v1/options/ws/real")
    with pytest.raises(SafetyGateViolation):
        validate_deriv_demo_ws_url("wss://api.derivws.com/trading/v1/options/ws/real?otp=abc", require_otp=True)
    gate.verify_endpoint_is_demo("wss://api.derivws.com/trading/v1/options/ws/demo")


@pytest.mark.safety
def test_deriv_balance_mismatch_and_account_mismatch_rejected() -> None:
    async def scenario() -> None:
        rest = StaticRestTransport(
            {
                ("GET", "/trading/v1/options/accounts"): (
                    200,
                    {
                        "data": [
                            {
                                "account_id": "DOT90001111",
                                "account_type": "demo",
                                "currency": "USD",
                                "balance": 10000.00,
                            }
                        ]
                    },
                )
            }
        )
        adapter = DerivDemoAdapter(
            app_id="358ddi4u4kOf9fSoCqAAQ",
            api_token="pat_valid_secret_token_value_123456",
            rest_transport=rest,
            transport=StaticWsTransport(),
        )
        await adapter.verify_demo_account()

        with pytest.raises(DemoVerificationError):
            await adapter.execute_demo_trade(
                TradeRequest(
                    idempotency_key="mismatch-order",
                    account_reference="CR9999999",
                    symbol="EURUSD",
                    direction=TradeDirection.CALL,
                    stake=Decimal("10.00"),
                    currency="USD",
                    expiry_seconds=60,
                    proposal_id="prop-1",
                )
            )

    asyncio.run(scenario())


@pytest.mark.safety
@pytest.mark.parametrize("status_code,code", [(401, "Unauthorized"), (403, "AccessDenied")])
def test_deriv_auth_or_permission_errors_never_leak_pat(status_code: int, code: str) -> None:
    secret_token = "pat_SUPER_SECRET_DERIV_TOKEN_9876543210"
    rest = StaticRestTransport(
        {
            ("GET", "/trading/v1/options/accounts"): (
                status_code,
                {
                    "errors": [
                        {
                            "status": status_code,
                            "code": code,
                            "message": f"Rejected credential {secret_token}",
                        }
                    ]
                },
            )
        }
    )
    with pytest.raises(SecurityError) as exc_info:
        asyncio.run(
            DerivRestAuthenticator.verify_demo_account(
                rest,
                app_id="358ddi4u4kOf9fSoCqAAQ",
                api_token=secret_token,
            )
        )
    assert secret_token not in str(exc_info.value)
    assert "pat_***REDACTED***" in str(exc_info.value)
