"""Phase 8 fault-injection and failure recovery integration tests."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.brokers.base_adapter import Quote, TradeDirection, TradeExecutionResult, TradeRequest, TradeStatusResult
from app.core.event_bus import EventBus
from app.core.exceptions import BrokerConnectionError
from app.core.state_manager import OperationalState, StateManager
from app.execution.coordinator import ExecutionCoordinator
from app.execution.order_manager import OrderManager
from app.intelligence.expected_value import ExpectedValueEngine
from app.intelligence.hybrid_engine import HybridPrediction, PredictionValidationStatus
from app.monitoring.alerts import AlertManager
from app.monitoring.metrics import MetricsCollector
from app.risk.circuit_breaker import CircuitBreaker
from app.risk.daily_limits import DailyLimitTracker
from app.risk.risk_manager import RiskManager
from app.risk.safety_gate import DemoSafetyGate
from app.risk.stake_calculator import StakeCalculator
from app.strategies.base import SignalDirection
from tests.broker_simulation.simulated_adapter import SimulatedTestBrokerAdapter


class _FaultyBrokerAdapter(SimulatedTestBrokerAdapter):
    def __init__(self) -> None:
        super().__init__()
        self.fail_quote = False
        self.uncertain_buy = False
        self.next_outcome = "WIN"
        self.next_net_pnl = Decimal("8.20")
        self.contract_seq = 0

    async def get_quote(
        self,
        *,
        symbol: str,
        direction: TradeDirection,
        stake: Decimal,
        expiry_seconds: int,
        currency: str,
    ) -> Quote:
        if self.fail_quote:
            raise BrokerConnectionError("Simulated network outage during quote.")
        return await super().get_quote(
            symbol=symbol,
            direction=direction,
            stake=stake,
            expiry_seconds=expiry_seconds,
            currency=currency,
        )

    async def execute_demo_trade(self, request: TradeRequest) -> TradeExecutionResult:
        if self.uncertain_buy:
            return TradeExecutionResult(
                accepted=False,
                broker_name=self.broker_name,
                broker_contract_id=None,
                idempotency_key=request.idempotency_key,
                entry_price=None,
                executed_at=datetime.now(timezone.utc),
                status="RECONCILIATION_REQUIRED",
                error_message="Simulated disconnect mid-buy",
            )
        self.contract_seq += 1
        return TradeExecutionResult(
            accepted=True,
            broker_name=self.broker_name,
            broker_contract_id=f"FAULT-SIM-{self.contract_seq}",
            idempotency_key=request.idempotency_key,
            entry_price=Decimal("1.08500"),
            executed_at=datetime.now(timezone.utc),
            status="OPEN",
        )

    async def get_account_information(self):
        base = await super().get_account_information()
        return type(base)(
            broker_name=base.broker_name,
            account_reference=base.account_reference,
            account_mode=base.account_mode,
            is_demo_verified=base.is_demo_verified,
            currency=base.currency,
            balance=Decimal("1000.00"),
            verified_at=base.verified_at,
        )

    async def get_trade_status(self, broker_contract_id: str) -> TradeStatusResult:
        return TradeStatusResult(
            broker_contract_id=broker_contract_id,
            status="SETTLED",
            is_settled=True,
            outcome=self.next_outcome,
            entry_price=Decimal("1.08500"),
            exit_price=Decimal("1.08450"),
            gross_payout=Decimal("18.20") if self.next_outcome == "WIN" else Decimal("0"),
            net_profit_loss=self.next_net_pnl,
            reconciled_at=datetime.now(timezone.utc),
        )


def _build_stack():
    class _Cfg:
        demo_mode = True
        allow_live_trading = False

    bus = EventBus()
    sm = StateManager(initial_state=OperationalState.MONITORING)
    rm = RiskManager(
        safety_gate=DemoSafetyGate(_Cfg()),  # type: ignore[arg-type]
        stake_calculator=StakeCalculator(),
        daily_limits=DailyLimitTracker(max_daily_loss_pct=Decimal("0.03")),
        circuit_breaker=CircuitBreaker(
            max_consecutive_losses=3,
            cooldown_minutes=30,
            max_trades_per_hour=20,
            max_simultaneous_contracts=1,
            min_payout_pct=Decimal("0.75"),
        ),
    )
    coord = ExecutionCoordinator(
        state_manager=sm,
        risk_manager=rm,
        ev_engine=ExpectedValueEngine(min_payout_rate=Decimal("0.75")),
        order_manager=OrderManager(),
        metrics=MetricsCollector(),
        alerts=AlertManager(event_bus=bus),
        event_bus=bus,
    )
    return coord, sm, rm


def _prediction(ts: datetime | None = None) -> HybridPrediction:
    return HybridPrediction(
        instrument="EURUSD",
        predicted_direction=SignalDirection.CALL,
        estimated_probability=0.66,
        model_version="v1.0.0-calibrated",
        confidence_score=0.72,
        supporting_features={},
        prediction_timestamp=ts or datetime.now(timezone.utc),
        validation_status=PredictionValidationStatus.VALID,
        explanation="Fault recovery test edge.",
    )


@pytest.mark.integration
def test_quote_disconnect_and_reconciliation_recovery_flow() -> None:
    async def scenario() -> None:
        coord, sm, _rm = _build_stack()
        adapter = _FaultyBrokerAdapter()
        await sm.transition(OperationalState.DEMO_ACTIVE, reason="Begin soak", actor="test")

        # 1. Quote failure -> CONNECTION_ERROR state + alert
        adapter.fail_quote = True
        out1 = await coord.process_opportunity(
            adapter=adapter,
            prediction=_prediction(),
            expiry_seconds=60,
            endpoint_url="wss://ws.derivws.com/websockets/v3",
        )
        assert out1.executed is False
        assert out1.stage == "BROKER_QUOTE"
        assert sm.current_state == OperationalState.CONNECTION_ERROR

        # Operator recovers via MONITORING -> DEMO_ACTIVE
        adapter.fail_quote = False
        await sm.transition(OperationalState.MONITORING, reason="Feed restored", actor="operator")
        await sm.transition(OperationalState.DEMO_ACTIVE, reason="Resume demo", actor="operator")

        # 2. Uncertain buy -> RECONCILIATION_REQUIRED and blocks further execution
        adapter.uncertain_buy = True
        out2 = await coord.process_opportunity(
            adapter=adapter,
            prediction=_prediction(),
            expiry_seconds=60,
            endpoint_url="wss://ws.derivws.com/websockets/v3",
        )
        assert out2.stage == "EXECUTION_UNCERTAIN"
        assert sm.current_state == OperationalState.RECONCILIATION_REQUIRED

        # Cannot jump back directly to DEMO_ACTIVE without resolving via PAUSED/STOPPED
        assert sm.can_transition(OperationalState.DEMO_ACTIVE) is False

    asyncio.run(scenario())


@pytest.mark.integration
def test_consecutive_losses_cooldown_and_daily_loss_halt_enforcement() -> None:
    async def scenario() -> None:
        coord, sm, rm = _build_stack()
        adapter = _FaultyBrokerAdapter()
        await sm.transition(OperationalState.DEMO_ACTIVE, reason="Start test", actor="test")

        balance = Decimal("1000.00")
        adapter.next_outcome = "LOSS"
        adapter.next_net_pnl = Decimal("-10.00")

        # Execute & settle 3 consecutive losing trades (3 * -10 = -30 -> 3.0% daily loss AND 3 losses)
        for _ in range(3):
            res = await coord.process_opportunity(
                adapter=adapter,
                prediction=_prediction(),
                expiry_seconds=60,
                endpoint_url="wss://ws.derivws.com/websockets/v3",
            )
            assert res.executed is True
            updates = await coord.poll_and_apply_settlements(
                adapter=adapter,
                current_balance=balance,
            )
            assert len(updates) == 1
            balance += updates[0].net_profit_loss

        # 3% daily loss halt trips RISK_HALTED cleanly with no auto-restart
        assert sm.current_state == OperationalState.RISK_HALTED
        assert rm.daily_limits.get_status().is_halted is True

        # Even advancing day rollover does not auto-clear daily halt
        tomorrow = datetime.now(timezone.utc) + timedelta(days=1)
        rm.daily_limits.initialize_day(balance=balance, now=tomorrow)
        assert rm.daily_limits.get_status().is_halted is True

    asyncio.run(scenario())
