"""Safety tests verifying Phase 9 IMPLEMENTATION_PENDING broker placeholders fail closed."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from app.brokers import (
    AdapterStatus,
    BrokerRegistry,
    IQOptionPendingAdapter,
    OlympTradePendingAdapter,
    PocketOptionPendingAdapter,
    QuotexPendingAdapter,
    register_pending_adapters,
)
from app.brokers.base_adapter import AccountInfo, AccountMode, TradeDirection, TradeRequest
from app.core.exceptions import BrokerNotImplementedError, SafetyGateViolation
from app.core.state_manager import OperationalState
from app.risk.safety_gate import DemoSafetyGate


@pytest.mark.safety
@pytest.mark.parametrize(
    "adapter_cls",
    [
        PocketOptionPendingAdapter,
        QuotexPendingAdapter,
        IQOptionPendingAdapter,
        OlympTradePendingAdapter,
    ],
)
def test_pending_broker_adapters_fail_closed(adapter_cls) -> None:
    adapter = adapter_cls()
    assert adapter.adapter_status == AdapterStatus.IMPLEMENTATION_PENDING

    registry = BrokerRegistry()
    register_pending_adapters(registry)
    assert registry.has_broker(adapter.broker_name)

    with pytest.raises(BrokerNotImplementedError):
        registry.get(adapter.broker_name, require_ready=True)

    with pytest.raises(BrokerNotImplementedError):
        asyncio.run(adapter.connect())

    with pytest.raises(BrokerNotImplementedError):
        asyncio.run(adapter.verify_demo_account())

    class _Cfg:
        demo_mode = True
        allow_live_trading = False

    gate = DemoSafetyGate(_Cfg())  # type: ignore[arg-type]
    with pytest.raises(SafetyGateViolation):
        gate.authorize_demo_execution(
            adapter=adapter,
            account=AccountInfo(
                broker_name=adapter.broker_name,
                account_reference="VRTC-0001",
                account_mode=AccountMode.DEMO,
                is_demo_verified=True,
                currency="USD",
                balance=Decimal("1000.00"),
                verified_at=datetime.now(timezone.utc),
            ),
            request=TradeRequest(
                idempotency_key="pending-block-test",
                account_reference="VRTC-0001",
                symbol="EURUSD",
                direction=TradeDirection.CALL,
                stake=Decimal("10.00"),
                currency="USD",
                expiry_seconds=60,
            ),
            operational_state=OperationalState.DEMO_ACTIVE,
            endpoint_url="wss://ws.derivws.com/websockets/v3",
        )
