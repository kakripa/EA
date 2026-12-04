"""Critical safety gate tests verifying strict rejection of live/unverified accounts."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

import pytest

from app.brokers.base_adapter import (
    AccountInfo,
    AccountMode,
    AdapterStatus,
    TradeDirection,
    TradeRequest,
)
from app.core.exceptions import DemoVerificationError, SafetyGateViolation
from app.core.state_manager import OperationalState
from app.risk.safety_gate import DemoSafetyGate
from tests.broker_simulation.simulated_adapter import SimulatedTestBrokerAdapter


def _sample_request(account_reference: str = "VRTC-TEST-001") -> TradeRequest:
    return TradeRequest(
        idempotency_key="idem-001",
        account_reference=account_reference,
        symbol="EURUSD",
        direction=TradeDirection.CALL,
        stake=Decimal("10.00"),
        currency="USD",
        expiry_seconds=60,
    )


@pytest.mark.safety
def test_safety_gate_accepts_verified_demo_execution(test_settings) -> None:
    gate = DemoSafetyGate(test_settings)
    adapter = SimulatedTestBrokerAdapter(adapter_status=AdapterStatus.READY)
    account = AccountInfo(
        broker_name="simulated_demo_broker",
        account_reference="VRTC-TEST-001",
        account_mode=AccountMode.DEMO,
        is_demo_verified=True,
        currency="USD",
        balance=Decimal("1000.00"),
        verified_at=datetime.now(timezone.utc),
    )

    receipt = gate.authorize_demo_execution(
        adapter=adapter,
        account=account,
        request=_sample_request("VRTC-TEST-001"),
        operational_state=OperationalState.DEMO_ACTIVE,
        endpoint_url="wss://ws.derivws.com/websockets/v3",
    )
    assert receipt.verified is True
    assert receipt.account_mode == AccountMode.DEMO


@pytest.mark.safety
@pytest.mark.parametrize("bad_mode", [AccountMode.REAL, AccountMode.UNKNOWN])
def test_safety_gate_rejects_real_or_unknown_account_modes(
    test_settings, bad_mode: AccountMode
) -> None:
    gate = DemoSafetyGate(test_settings)
    adapter = SimulatedTestBrokerAdapter(adapter_status=AdapterStatus.READY)
    account = AccountInfo(
        broker_name="deriv",
        account_reference="CR123456",
        account_mode=bad_mode,
        is_demo_verified=True,
        currency="USD",
        balance=Decimal("1000.00"),
        verified_at=datetime.now(timezone.utc),
    )

    with pytest.raises(DemoVerificationError):
        gate.authorize_demo_execution(
            adapter=adapter,
            account=account,
            request=_sample_request("CR123456"),
            operational_state=OperationalState.DEMO_ACTIVE,
            endpoint_url="wss://ws.derivws.com/websockets/v3",
        )


@pytest.mark.safety
def test_safety_gate_rejects_unverified_demo_label(test_settings) -> None:
    gate = DemoSafetyGate(test_settings)
    adapter = SimulatedTestBrokerAdapter(adapter_status=AdapterStatus.READY)
    account = AccountInfo(
        broker_name="deriv",
        account_reference="VRTC-UNVERIFIED",
        account_mode=AccountMode.DEMO,
        is_demo_verified=False,
        currency="USD",
        balance=Decimal("1000.00"),
        verified_at=datetime.now(timezone.utc),
    )

    with pytest.raises(DemoVerificationError):
        gate.authorize_demo_execution(
            adapter=adapter,
            account=account,
            request=_sample_request("VRTC-UNVERIFIED"),
            operational_state=OperationalState.DEMO_ACTIVE,
            endpoint_url="wss://ws.derivws.com/websockets/v3",
        )


@pytest.mark.safety
def test_safety_gate_rejects_pending_adapter_and_non_active_state(test_settings) -> None:
    gate = DemoSafetyGate(test_settings)
    pending_adapter = SimulatedTestBrokerAdapter(
        adapter_status=AdapterStatus.IMPLEMENTATION_PENDING
    )
    account = AccountInfo(
        broker_name="simulated_demo_broker",
        account_reference="VRTC-TEST-001",
        account_mode=AccountMode.DEMO,
        is_demo_verified=True,
        currency="USD",
        balance=Decimal("1000.00"),
        verified_at=datetime.now(timezone.utc),
    )

    with pytest.raises(SafetyGateViolation):
        gate.authorize_demo_execution(
            adapter=pending_adapter,
            account=account,
            request=_sample_request("VRTC-TEST-001"),
            operational_state=OperationalState.DEMO_ACTIVE,
            endpoint_url="wss://ws.derivws.com/websockets/v3",
        )

    ready_adapter = SimulatedTestBrokerAdapter(adapter_status=AdapterStatus.READY)
    with pytest.raises(SafetyGateViolation):
        gate.authorize_demo_execution(
            adapter=ready_adapter,
            account=account,
            request=_sample_request("VRTC-TEST-001"),
            operational_state=OperationalState.MONITORING,
            endpoint_url="wss://ws.derivws.com/websockets/v3",
        )
