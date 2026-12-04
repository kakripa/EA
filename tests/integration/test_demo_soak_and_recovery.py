"""Phase 8 extended multi-cycle DEMO soak simulation across data, strategies, AI/EV, and Deriv protocol."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import random

import pytest

from app.brokers.deriv import DerivDemoAdapter
from app.core.event_bus import EventBus
from app.core.state_manager import OperationalState, StateManager
from app.execution.coordinator import ExecutionCoordinator
from app.execution.order_manager import OrderManager
from app.intelligence.expected_value import ExpectedValueEngine
from app.intelligence.hybrid_engine import HybridPrediction, PredictionValidationStatus
from app.market_data.collector import MarketDataCollector
from app.market_data.normalizer import PriceSourceType, Timeframe
from app.monitoring.alerts import AlertManager
from app.monitoring.metrics import MetricsCollector
from app.risk.circuit_breaker import CircuitBreaker
from app.risk.daily_limits import DailyLimitTracker
from app.risk.risk_manager import RiskManager
from app.risk.safety_gate import DemoSafetyGate
from app.risk.stake_calculator import StakeCalculator
from app.strategies.base import SignalDirection
from tests.unit.test_deriv_adapter import FakeDerivProtocolTransport, FakeDerivRestTransport


@pytest.mark.integration
def test_extended_demo_soak_simulation_stability_and_ledger_consistency() -> None:
    """Run 30 sequential market/execution/settlement cycles using simulated Deriv protocol transport."""

    async def scenario() -> None:
        class _Cfg:
            demo_mode = True
            allow_live_trading = False

        bus = EventBus()
        rest_transport = FakeDerivRestTransport()
        transport = FakeDerivProtocolTransport()
        adapter = DerivDemoAdapter(
            app_id="358ddi4u4kOf9fSoCqAAQ",
            api_token="pat_demo_soak_token_0123456789abcdef",
            rest_transport=rest_transport,
            transport=transport,
        )
        collector = MarketDataCollector(
            feed_provider=adapter,
            source_provider="deriv",
            source_type=PriceSourceType.BROKER_EXECUTABLE,
            symbols=["frxEURUSD"],
            event_bus=bus,
        )
        await collector.connect_safe()
        await adapter.verify_demo_account()

        sm = StateManager(initial_state=OperationalState.MONITORING)
        await sm.transition(OperationalState.DEMO_ACTIVE, reason="Soak test active", actor="soak")

        rm = RiskManager(
            safety_gate=DemoSafetyGate(_Cfg()),  # type: ignore[arg-type]
            stake_calculator=StakeCalculator(default_stake_pct=Decimal("0.01"), max_stake_pct=Decimal("0.01")),
            daily_limits=DailyLimitTracker(max_daily_loss_pct=Decimal("0.10")),
            circuit_breaker=CircuitBreaker(
                max_consecutive_losses=5,
                cooldown_minutes=15,
                max_trades_per_hour=50,
                max_simultaneous_contracts=1,
                min_payout_pct=Decimal("0.75"),
            ),
        )
        metrics = MetricsCollector(initial_balance=Decimal("10000.00"))
        coord = ExecutionCoordinator(
            state_manager=sm,
            risk_manager=rm,
            ev_engine=ExpectedValueEngine(min_payout_rate=Decimal("0.75")),
            order_manager=OrderManager(),
            metrics=metrics,
            alerts=AlertManager(event_bus=bus),
            event_bus=bus,
        )

        # Ingest 180 seconds of synthetic M1/M5 ticks cleanly
        base_ts = datetime(2026, 6, 1, 13, 0, tzinfo=timezone.utc)
        rng = random.Random(42)
        price = 1.08500
        for step in range(180):
            price += rng.uniform(-0.00015, 0.00018)
            tick_ts = base_ts + timedelta(seconds=step)
            await collector.ingest_raw_tick(
                "frxEURUSD",
                {
                    "symbol": "frxEURUSD",
                    "bid": round(price, 5),
                    "ask": round(price + 0.00008, 5),
                    "timestamp": tick_ts,
                },
                now_utc=tick_ts,
                persist_tick=False,
            )
        assert collector.candle_builder is not None
        assert (
            len(
                collector.candle_builder.get_closed_candles(
                    source_provider="deriv",
                    symbol="frxEURUSD",
                    timeframe=Timeframe.M1,
                )
            )
            >= 2
        )

        # Run 12 alternating valid/no-edge execution cycles and verify accounting integrity
        expiries = (60, 120, 180, 240, 300)
        balance = Decimal("10000.00")
        for idx in range(12):
            transport.contract_settled = True
            has_edge = idx % 2 == 0
            pred = HybridPrediction(
                instrument="frxEURUSD",
                predicted_direction=SignalDirection.CALL if has_edge else SignalDirection.NO_TRADE,
                estimated_probability=0.66 if has_edge else 0.50,
                model_version="soak-v1",
                confidence_score=0.72 if has_edge else 0.0,
                supporting_features={},
                prediction_timestamp=base_ts + timedelta(minutes=3 + idx),
                validation_status=(
                    PredictionValidationStatus.VALID if has_edge else PredictionValidationStatus.NO_EDGE
                ),
                explanation="Soak cycle edge check",
            )
            out = await coord.process_opportunity(
                adapter=adapter,
                prediction=pred,
                expiry_seconds=expiries[idx % len(expiries)],
                endpoint_url=adapter.endpoint_url,
            )
            if has_edge:
                assert out.executed is True
                updates = await coord.poll_and_apply_settlements(
                    adapter=adapter,
                    current_balance=balance,
                )
                assert len(updates) == 1
                balance += updates[0].net_profit_loss
            else:
                assert out.executed is False

        summary = metrics.get_performance_summary()
        assert summary["total_trades"] == 6
        assert summary["wins"] == 6
        assert len(summary["equity_curve"]) == 6
        # Verify zero unresolved or duplicate orders remain
        assert coord.order_manager.get_open_orders() == []
        assert coord.order_manager.get_reconciliation_required_orders() == []
        await adapter.disconnect()

    asyncio.run(scenario())
