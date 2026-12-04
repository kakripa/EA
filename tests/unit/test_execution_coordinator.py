"""Unit tests for Phase 7 ExecutionCoordinator, OrderManager, ContractMonitor, and Reconciliation."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from app.brokers.base_adapter import TradeExecutionResult, TradeRequest
from app.core.event_bus import EventBus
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


class _UncertainBuyAdapter(SimulatedTestBrokerAdapter):
    async def execute_demo_trade(self, request: TradeRequest) -> TradeExecutionResult:
        return TradeExecutionResult(
            accepted=False,
            broker_name=self.broker_name,
            broker_contract_id=None,
            idempotency_key=request.idempotency_key,
            entry_price=None,
            executed_at=datetime.now(timezone.utc),
            status="RECONCILIATION_REQUIRED",
            error_message="Simulated socket drop on buy",
        )


def _valid_prediction(*, probability: float = 0.65) -> HybridPrediction:
    return HybridPrediction(
        instrument="EURUSD",
        predicted_direction=SignalDirection.CALL,
        estimated_probability=probability,
        model_version="v1.0.0-calibrated",
        confidence_score=0.70,
        supporting_features={"p_technical": 0.65},
        prediction_timestamp=datetime.now(timezone.utc),
        validation_status=PredictionValidationStatus.VALID,
        explanation="Strong validated bullish edge.",
    )


def _build_coordinator(test_settings=None):
    class _FallbackSettings:
        demo_mode = True
        allow_live_trading = False
        default_stake_pct = Decimal("0.01")
        max_stake_pct = Decimal("0.01")
        max_daily_loss_pct = Decimal("0.03")
        max_consecutive_losses = 3
        max_trades_per_hour = 6
        max_simultaneous_contracts = 1
        min_payout_pct = Decimal("0.75")
        consecutive_loss_cooldown_minutes = 30
        martingale_enabled = False
        grid_trading_enabled = False
        stake_doubling_enabled = False
        auto_restart_after_daily_loss = False

    cfg = test_settings or _FallbackSettings()
    bus = EventBus()
    sm = StateManager(initial_state=OperationalState.MONITORING)
    rm = RiskManager(
        safety_gate=DemoSafetyGate(cfg),
        stake_calculator=StakeCalculator(),
        daily_limits=DailyLimitTracker(),
        circuit_breaker=CircuitBreaker(),
    )
    coordinator = ExecutionCoordinator(
        state_manager=sm,
        risk_manager=rm,
        ev_engine=ExpectedValueEngine(min_payout_rate=Decimal("0.75")),
        order_manager=OrderManager(),
        metrics=MetricsCollector(),
        alerts=AlertManager(event_bus=bus),
        event_bus=bus,
    )
    return coordinator, sm


@pytest.mark.unit
def test_execution_coordinator_full_demo_trade_and_settlement(test_settings=None) -> None:
    async def scenario() -> None:
        coordinator, sm = _build_coordinator(test_settings)
        adapter = SimulatedTestBrokerAdapter()
        await adapter.connect()
        await adapter.authenticate()

        # Blocked when only MONITORING (must be DEMO_ACTIVE)
        blocked = await coordinator.process_opportunity(
            adapter=adapter,
            prediction=_valid_prediction(),
            expiry_seconds=60,
            endpoint_url="wss://ws.derivws.com/websockets/v3",
        )
        assert blocked.executed is False
        assert blocked.stage == "STATE_CHECK"

        await sm.transition(OperationalState.DEMO_ACTIVE, reason="Test active", actor="pytest")

        # Negative EV blocked even in DEMO_ACTIVE
        neg_ev = await coordinator.process_opportunity(
            adapter=adapter,
            prediction=_valid_prediction(probability=0.52),
            expiry_seconds=60,
            endpoint_url="wss://ws.derivws.com/websockets/v3",
        )
        assert neg_ev.executed is False
        assert neg_ev.stage == "EV_GATE"

        # Valid positive-EV opportunity executes
        ok = await coordinator.process_opportunity(
            adapter=adapter,
            prediction=_valid_prediction(probability=0.65),
            expiry_seconds=60,
            endpoint_url="wss://ws.derivws.com/websockets/v3",
        )
        assert ok.executed is True
        assert ok.broker_contract_id == "SIM-CONTRACT-1"

        # Settlement polling updates metrics & clears concurrent contract slot
        updates = await coordinator.poll_and_apply_settlements(
            adapter=adapter,
            current_balance=Decimal("10000.00"),
        )
        assert len(updates) == 1
        assert updates[0].outcome == "WIN"
        perf = coordinator.metrics.get_performance_summary()
        assert perf["total_trades"] == 1
        assert perf["wins"] == 1

    asyncio.run(scenario())


@pytest.mark.unit
def test_execution_coordinator_triggers_reconciliation_required_on_uncertain_buy(test_settings=None) -> None:
    async def scenario() -> None:
        coordinator, sm = _build_coordinator(test_settings)
        await sm.transition(OperationalState.DEMO_ACTIVE, reason="Test active", actor="pytest")
        adapter = _UncertainBuyAdapter()

        res = await coordinator.process_opportunity(
            adapter=adapter,
            prediction=_valid_prediction(probability=0.68),
            expiry_seconds=60,
            endpoint_url="wss://ws.derivws.com/websockets/v3",
        )
        assert res.executed is False
        assert res.stage == "EXECUTION_UNCERTAIN"
        assert sm.current_state == OperationalState.RECONCILIATION_REQUIRED

    asyncio.run(scenario())
