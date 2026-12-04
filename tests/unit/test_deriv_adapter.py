"""Protocol-level unit tests for DerivDemoAdapter (New Deriv REST PAT + OTP Options API).

Note: These tests exercise the official Deriv REST + OTP + WebSocket JSON schemas using
deterministic in-memory transport fixtures without opening live external network connections.
"""

from __future__ import annotations

import asyncio
from decimal import Decimal
from typing import Any

import pytest

from app.brokers.base_adapter import AccountMode, AdapterStatus, TradeDirection, TradeRequest
from app.brokers.deriv import (
    DerivDemoAdapter,
    build_deriv_ws_url,
    normalize_deriv_forex_symbol,
    parse_deriv_duration_seconds,
    sanitize_deriv_endpoint,
    validate_deriv_app_id,
    validate_deriv_demo_ws_url,
)
from app.core.exceptions import (
    BrokerConnectionError,
    BrokerError,
    SafetyGateViolation,
    SecurityError,
)


class FakeDerivRestTransport:
    """In-memory Deriv REST API simulator for ``/trading/v1/options/accounts`` and ``/otp``."""

    def __init__(self, *, accounts_data: list[dict[str, Any]] | None = None) -> None:
        self._base_url = "https://api.derivws.com"
        self.calls: list[tuple[str, str, dict[str, str]]] = []
        self.otp_counter = 0
        self.accounts_data = accounts_data or [
            {
                "account_id": "CR9990001",
                "account_type": "real",
                "currency": "USD",
                "balance": 500.00,
                "group": "row",
            },
            {
                "account_id": "DOT90001234",
                "account_type": "demo",
                "currency": "USD",
                "balance": 10000.00,
                "group": "row",
            },
        ]

    @property
    def base_url(self) -> str:
        return self._base_url

    async def request(
        self,
        method: str,
        path: str,
        *,
        headers: dict[str, str],
        json_body: dict[str, Any] | None = None,
        timeout: float = 15.0,
    ) -> tuple[int, dict[str, Any]]:
        del json_body, timeout
        self.calls.append((method, path, dict(headers)))

        auth_header = headers.get("Authorization", "")
        app_id_header = headers.get("Deriv-App-ID", "")
        if not auth_header.startswith("Bearer pat_") or not app_id_header:
            return 401, {
                "errors": [{"status": 401, "code": "Unauthorized", "message": "Invalid credentials"}]
            }

        if method == "GET" and path == "/trading/v1/options/accounts":
            return 200, {"data": self.accounts_data}

        if method == "POST" and path.startswith("/trading/v1/options/accounts/") and path.endswith("/otp"):
            self.otp_counter += 1
            return 200, {
                "data": {
                    "url": f"wss://api.derivws.com/trading/v1/options/ws/demo?otp=singleuse_otp_{self.otp_counter}"
                }
            }

        return 404, {"errors": [{"status": 404, "code": "NotFound", "message": "Unknown route"}]}


class FakeDerivProtocolTransport:
    """In-memory Deriv New Options API WebSocket simulator validating schema updates."""

    def __init__(self, *, url_provider: Any = None) -> None:
        self._connected = False
        self._sanitized_endpoint_url = "wss://api.derivws.com/trading/v1/options/ws/demo"
        self._url_provider = url_provider
        self.connected_raw_urls: list[str] = []
        self.sent_payloads: list[dict[str, Any]] = []
        self.fail_next_buy = False
        self.fail_first_reconcile = False
        self.contract_settled = False

    @property
    def is_connected(self) -> bool:
        return self._connected

    @property
    def endpoint_url(self) -> str:
        return self._sanitized_endpoint_url

    async def connect(self) -> None:
        if self._url_provider is not None:
            raw_url = await self._url_provider()
            validate_deriv_demo_ws_url(raw_url, require_otp=True, allow_public=False)
            self.connected_raw_urls.append(raw_url)
            self._sanitized_endpoint_url = sanitize_deriv_endpoint(raw_url)
        self._connected = True

    async def close(self) -> None:
        self._connected = False

    async def request(self, payload: dict[str, Any], *, timeout: float = 15.0) -> dict[str, Any]:
        del timeout
        if not self._connected:
            raise BrokerConnectionError("Simulated Deriv transport is disconnected.")
        self.sent_payloads.append(dict(payload))

        if "active_symbols" in payload:
            assert "product_type" not in payload
            return {
                "active_symbols": [
                    {
                        "underlying_symbol": "frxEURUSD",
                        "underlying_symbol_name": "EUR/USD",
                        "market": "forex",
                        "exchange_is_open": 1,
                        "is_trading_suspended": 0,
                        "pip_size": 5,
                    },
                    {
                        "underlying_symbol": "R_100",
                        "underlying_symbol_name": "Volatility 100 Index",
                        "market": "synthetic_index",
                        "exchange_is_open": 1,
                        "is_trading_suspended": 0,
                        "pip_size": 2,
                    },
                ]
            }
        if "contracts_for" in payload:
            assert "product_type" not in payload
            assert "currency" not in payload
            return {
                "contracts_for": {
                    "available": [
                        {
                            "underlying_symbol": "frxEURUSD",
                            "contract_type": "CALL",
                            "min_contract_duration": "15s",
                            "max_contract_duration": "300s",
                        },
                        {
                            "underlying_symbol": "frxEURUSD",
                            "contract_type": "PUT",
                            "min_contract_duration": "1m",
                            "max_contract_duration": "5m",
                        },
                        {
                            "underlying_symbol": "frxEURUSD",
                            "contract_type": "CALL",
                            "min_contract_duration": "1h",
                            "max_contract_duration": "1d",
                        },
                    ]
                }
            }
        if "ticks_history" in payload:
            assert isinstance(payload.get("count"), int)
            return {
                "history": {
                    "prices": [1.08495, 1.08502, 1.08510],
                    "times": [1735689600, 1735689602, 1735689604],
                }
            }
        if "proposal" in payload:
            # New API requires underlying_symbol, not legacy symbol
            assert "underlying_symbol" in payload
            assert "symbol" not in payload
            return {
                "proposal": {
                    "id": "0194c45b-7b02-7a0e-87bf-4e7834bc6e8b",
                    "ask_price": 10.00,
                    "payout": 18.20,
                    "spot": 1.08510,
                    "date_start": 1735689605,
                }
            }
        if "buy" in payload:
            if self.fail_next_buy:
                self.fail_next_buy = False
                raise BrokerConnectionError("Simulated network drop during buy.")
            return {
                "buy": {
                    "contract_id": 246813579,
                    "buy_price": 10.00,
                    "purchase_time": 1735689605,
                    "start_time": 1735689605,
                    "balance_after": 9990.00,
                }
            }
        if "proposal_open_contract" in payload:
            if self.fail_first_reconcile:
                self.fail_first_reconcile = False
                raise BrokerConnectionError("Temporary socket reset during reconciliation.")
            if not self.contract_settled:
                return {
                    "proposal_open_contract": {
                        "contract_id": payload["contract_id"],
                        "status": "open",
                        "is_open": 1,
                        "is_expired": 0,
                        "entry_spot": "1.08510",
                        "payout": "18.20",
                        "profit": "0.00",
                        "currency": "USD",
                    }
                }
            return {
                "proposal_open_contract": {
                    "contract_id": payload["contract_id"],
                    "status": "won",
                    "is_open": 0,
                    "is_expired": 1,
                    "entry_spot": "1.08510",
                    "exit_spot": "1.08545",
                    "payout": "18.20",
                    "profit": "8.20",
                    "currency": "USD",
                }
            }
        raise BrokerError(f"Unhandled mock Deriv payload: {payload}")


@pytest.mark.unit
def test_deriv_url_app_id_and_duration_helpers() -> None:
    assert validate_deriv_app_id("358ddi4u4kOf9fSoCqAAQ") == "358ddi4u4kOf9fSoCqAAQ"
    url = build_deriv_ws_url(
        "wss://api.derivws.com/trading/v1/options/ws/demo?otp=secret_otp_123",
        "358ddi4u4kOf9fSoCqAAQ",
    )
    # Sanitized base endpoint never exposes OTP query parameter
    assert url == "wss://api.derivws.com/trading/v1/options/ws/demo"

    with pytest.raises(SafetyGateViolation):
        build_deriv_ws_url("ws://api.derivws.com/trading/v1/options/ws/demo", "358ddi4u4kOf9fSoCqAAQ")
    with pytest.raises(SafetyGateViolation):
        build_deriv_ws_url("wss://evil.example.com/trading/v1/options/ws/demo", "358ddi4u4kOf9fSoCqAAQ")
    with pytest.raises(SafetyGateViolation):
        build_deriv_ws_url("wss://api.derivws.com/trading/v1/options/ws/real", "358ddi4u4kOf9fSoCqAAQ")
    with pytest.raises(BrokerError):
        build_deriv_ws_url("wss://api.derivws.com/trading/v1/options/ws/demo", "   ")

    assert parse_deriv_duration_seconds("15s") == 15
    assert parse_deriv_duration_seconds("2m") == 120
    assert parse_deriv_duration_seconds("1h") == 3600
    assert normalize_deriv_forex_symbol("EUR/USD") == "frxEURUSD"
    assert normalize_deriv_forex_symbol("frxEURUSD") == "frxEURUSD"


@pytest.mark.unit
def test_deriv_adapter_full_demo_lifecycle_and_fresh_otp_per_reconnect() -> None:
    async def scenario() -> None:
        rest_transport = FakeDerivRestTransport()
        ws_holder: dict[str, FakeDerivProtocolTransport] = {}

        adapter: DerivDemoAdapter | None = None

        async def _otp_provider() -> str:
            assert adapter is not None
            return await adapter._fetch_fresh_demo_ws_url()

        ws_transport = FakeDerivProtocolTransport(url_provider=_otp_provider)
        ws_holder["ws"] = ws_transport

        adapter = DerivDemoAdapter(
            app_id="358ddi4u4kOf9fSoCqAAQ",
            api_token="pat_test_valid_token_0123456789abcdef",
            rest_transport=rest_transport,
            transport=ws_transport,
        )
        assert adapter.broker_name == "deriv"
        assert adapter.adapter_status == AdapterStatus.READY

        await adapter.connect()
        assert await adapter.authenticate() is True
        assert adapter.endpoint_url == "wss://api.derivws.com/trading/v1/options/ws/demo"
        assert "otp=" not in adapter.endpoint_url
        assert len(ws_transport.connected_raw_urls) == 1
        assert ws_transport.connected_raw_urls[0].endswith("otp=singleuse_otp_1")

        account = await adapter.verify_demo_account()
        assert account.account_mode == AccountMode.DEMO
        assert account.is_demo_verified is True
        # Accepts official account_type='demo' without requiring VRTC prefix
        assert account.account_reference == "DOT90001234"
        assert account.balance == Decimal("10000.0")

        # Verify Authorization: Bearer + Deriv-App-ID headers sent to REST endpoints
        first_headers = rest_transport.calls[0][2]
        assert first_headers["Deriv-App-ID"] == "358ddi4u4kOf9fSoCqAAQ"
        assert first_headers["Authorization"].startswith("Bearer pat_")

        rest_transport.accounts_data[1]["balance"] = 9990.00
        refreshed = await adapter.get_account_information()
        assert refreshed.balance == Decimal("9990.0")

        symbols = await adapter.get_available_symbols()
        assert len(symbols) == 1
        assert symbols[0].symbol == "frxEURUSD"
        assert symbols[0].pip_size == Decimal("0.00001")
        assert symbols[0].market == "forex"

        options = await adapter.get_contract_options("EURUSD")
        assert {(opt.contract_type, opt.duration_seconds) for opt in options} == {
            (TradeDirection.CALL, 60),
            (TradeDirection.PUT, 60),
            (TradeDirection.CALL, 120),
            (TradeDirection.PUT, 120),
            (TradeDirection.CALL, 180),
            (TradeDirection.PUT, 180),
            (TradeDirection.CALL, 240),
            (TradeDirection.PUT, 240),
            (TradeDirection.CALL, 300),
            (TradeDirection.PUT, 300),
        }

        ticks = await adapter.get_market_data("EURUSD", count=3)
        assert len(ticks) == 3
        assert ticks[0]["source_provider"] == "deriv"
        assert ticks[0]["source_type"] == "BROKER_EXECUTABLE"

        quote = await adapter.get_quote(
            symbol="EURUSD",
            direction=TradeDirection.CALL,
            stake=Decimal("10.00"),
            expiry_seconds=60,
            currency="USD",
        )
        assert quote.proposal_id == "0194c45b-7b02-7a0e-87bf-4e7834bc6e8b"
        assert quote.payout_rate == Decimal("0.8200")

        req = TradeRequest(
            idempotency_key="order-001",
            account_reference="DOT90001234",
            symbol="EURUSD",
            direction=TradeDirection.CALL,
            stake=Decimal("10.00"),
            currency="USD",
            expiry_seconds=60,
            proposal_id=quote.proposal_id,
        )
        exec_result = await adapter.execute_demo_trade(req)
        assert exec_result.accepted is True
        assert exec_result.broker_contract_id == "246813579"
        assert exec_result.entry_price is None  # buy_price stake is not mistaken for asset spot
        assert exec_result.status == "OPEN"

        # Duplicate idempotency_key must not resend buy over transport
        buy_count_before = sum(1 for item in ws_transport.sent_payloads if "buy" in item)
        dup_result = await adapter.execute_demo_trade(req)
        buy_count_after = sum(1 for item in ws_transport.sent_payloads if "buy" in item)
        assert dup_result.broker_contract_id == "246813579"
        assert buy_count_before == buy_count_after

        # Network drop on buy must mark RECONCILIATION_REQUIRED rather than assuming success
        ws_transport.fail_next_buy = True
        uncertain = await adapter.execute_demo_trade(
            TradeRequest(
                idempotency_key="order-002-dropped",
                account_reference="DOT90001234",
                symbol="EURUSD",
                direction=TradeDirection.PUT,
                stake=Decimal("10.00"),
                currency="USD",
                expiry_seconds=120,
            )
        )
        assert uncertain.accepted is False
        assert uncertain.status == "RECONCILIATION_REQUIRED"

        open_status = await adapter.get_trade_status("246813579")
        assert open_status.is_settled is False
        assert open_status.status == "OPEN"
        assert open_status.entry_price == Decimal("1.08510")

        # Settled + automatic fresh-OTP reconnect recovery during reconcile_trade
        ws_transport.contract_settled = True
        ws_transport.fail_first_reconcile = True
        reconciled = await adapter.reconcile_trade("246813579")
        assert reconciled.is_settled is True
        assert reconciled.outcome == "WIN"
        assert reconciled.exit_price == Decimal("1.08545")
        assert reconciled.net_profit_loss == Decimal("8.2")
        # Confirmed fresh OTP requested on reconnect (otp_2 != otp_1)
        assert len(ws_transport.connected_raw_urls) == 2
        assert ws_transport.connected_raw_urls[1].endswith("otp=singleuse_otp_2")

        await adapter.disconnect()
        assert adapter.verified_account is None
        assert not ws_transport.is_connected

    asyncio.run(scenario())


@pytest.mark.unit
def test_deriv_adapter_requires_valid_pat_format() -> None:
    rest = FakeDerivRestTransport()
    ws = FakeDerivProtocolTransport()
    with pytest.raises(SecurityError):
        DerivDemoAdapter(
            app_id="358ddi4u4kOf9fSoCqAAQ",
            api_token="   ",
            rest_transport=rest,
            transport=ws,
        )
    with pytest.raises(SecurityError):
        DerivDemoAdapter(
            app_id="358ddi4u4kOf9fSoCqAAQ",
            api_token="legacy_non_pat_token_12345",
            rest_transport=rest,
            transport=ws,
        )
