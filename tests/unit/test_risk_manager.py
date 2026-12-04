"""Unit tests for Phase 7 Risk Management components."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.brokers.base_adapter import AccountInfo, AccountMode, AdapterStatus, TradeDirection, TradeRequest
from app.core.exceptions import SafetyGateViolation
from app.core.state_manager import OperationalState
from app.risk.circuit_breaker import CircuitBreaker
from app.risk.daily_limits import DailyLimitTracker
from app.risk.risk_manager import RiskManager
from app.risk.safety_gate import DemoSafetyGate
from app.risk.stake_calculator import StakeCalculator
from tests.broker_simulation.simulated_adapter import SimulatedTestBrokerAdapter


@pytest.mark.unit
def test_stake_calculator_enforces_flat_cap_and_forbids_martingale() -> None:
    with pytest.raises(SafetyGateViolation):
        StakeCalculator(martingale_enabled=True)
    with pytest.raises(SafetyGateViolation):
        StakeCalculator(stake_doubling_enabled=True)

    calc = StakeCalculator(default_stake_pct=Decimal("0.01"), max_stake_pct=Decimal("0.01"))
    decision = calc.calculate_stake(
        account_balance=Decimal("1000.00"),
        requested_pct=Decimal("0.05"),
    )
    assert decision.approved is True
    assert decision.stake == Decimal("10.00")

    with pytest.raises(SafetyGateViolation):
        calc.calculate_stake(
            account_balance=Decimal("1000.00"),
            loss_multiplier=Decimal("2"),
        )


@pytest.mark.unit
def test_daily_limits_halt_at_3pct_and_never_auto_restart() -> None:
    tracker = DailyLimitTracker(max_daily_loss_pct=Decimal("0.03"))
    day1 = datetime(2026, 5, 1, 10, 0, tzinfo=timezone.utc)
    tracker.initialize_day(balance=Decimal("1000.00"), now=day1)

    s1 = tracker.record_trade_pnl(
        net_pnl=Decimal("-20.00"),
        current_balance=Decimal("980.00"),
        now=day1,
    )
    assert s1.is_halted is False

    s2 = tracker.record_trade_pnl(
        net_pnl=Decimal("-10.00"),
        current_balance=Decimal("970.00"),
        now=day1,
    )
    assert s2.is_halted is True

    # Day rollover MUST NOT auto-clear daily loss halt
    day2 = day1 + timedelta(days=1)
    tracker.initialize_day(balance=Decimal("970.00"), now=day2)
    assert tracker.get_status().is_halted is True

    tracker.operator_reset_halt(new_baseline_balance=Decimal("970.00"), now=day2)
    assert tracker.get_status().is_halted is False


@pytest.mark.unit
def test_circuit_breaker_cooldown_concurrency_hourly_cap_and_payout() -> None:
    cb = CircuitBreaker(
        max_consecutive_losses=3,
        cooldown_minutes=30,
        max_trades_per_hour=6,
        max_simultaneous_contracts=1,
        min_payout_pct=Decimal("0.75"),
    )
    t0 = datetime(2026, 5, 1, 12, 0, tzinfo=timezone.utc)

    # Low payout rejected
    low_payout = cb.evaluate(payout_rate=Decimal("0.70"), now=t0)
    assert low_payout.allowed is False

    # Open contract blocks 2nd concurrent trade
    cb.record_trade_opened(contract_key="k1", opened_at=t0)
    concurrent = cb.evaluate(payout_rate=Decimal("0.82"), now=t0 + timedelta(seconds=5))
    assert concurrent.allowed is False
    cb.record_trade_settled(contract_key="k1", outcome="LOSS", settled_at=t0 + timedelta(seconds=60))

    # Reach 3 consecutive losses -> 30-min cooldown
    cb.record_trade_opened(contract_key="k2", opened_at=t0 + timedelta(minutes=2))
    cb.record_trade_settled(contract_key="k2", outcome="LOSS", settled_at=t0 + timedelta(minutes=3))
    cb.record_trade_opened(contract_key="k3", opened_at=t0 + timedelta(minutes=4))
    cb.record_trade_settled(contract_key="k3", outcome="LOSS", settled_at=t0 + timedelta(minutes=5))

    blocked = cb.evaluate(payout_rate=Decimal("0.82"), now=t0 + timedelta(minutes=10))
    assert blocked.allowed is False
    assert blocked.consecutive_losses == 3

    resumed = cb.evaluate(payout_rate=Decimal("0.82"), now=t0 + timedelta(minutes=36))
    assert resumed.allowed is True

    # Hourly frequency cap check (k1..k3 already in last hour + 3 more = 6)
    for i in range(4, 7):
        cb.record_trade_opened(contract_key=f"k{i}", opened_at=t0 + timedelta(minutes=36 + i))
        cb.record_trade_settled(contract_key=f"k{i}", outcome="WIN", settled_at=t0 + timedelta(minutes=37 + i))

    freq_blocked = cb.evaluate(payout_rate=Decimal("0.82"), now=t0 + timedelta(minutes=45))
    assert freq_blocked.allowed is False
    assert freq_blocked.trades_in_last_hour == 6


@pytest.mark.unit
def test_risk_manager_evaluates_proposal_and_issues_safety_receipt(test_settings) -> None:
    rm = RiskManager.from_settings(test_settings, safety_gate=DemoSafetyGate(test_settings))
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
    req = TradeRequest(
        idempotency_key="rm-test-1",
        account_reference="VRTC-TEST-001",
        symbol="EURUSD",
        direction=TradeDirection.CALL,
        stake=Decimal("10.00"),
        currency="USD",
        expiry_seconds=60,
    )
    res = rm.evaluate_proposal(
        adapter=adapter,
        account=account,
        request=req,
        payout_rate=Decimal("0.82"),
        operational_state=OperationalState.DEMO_ACTIVE,
        endpoint_url="wss://ws.derivws.com/websockets/v3",
    )
    assert res.approved is True
    assert res.stake == Decimal("10.00")
    assert res.safety_receipt is not None and res.safety_receipt.verified is True
