"""Unit tests for all independent strategies, StrategyManager, and SignalAggregator."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.market_data.normalizer import OHLCCandle, PriceSourceType, Timeframe
from app.strategies.base import MarketSnapshot, SignalDirection, StrategySignal, ValidationStatus
from app.strategies.signal_aggregator import SignalAggregator
from app.strategies.strategy_manager import StrategyManager


def _make_series(
    closes: list[float],
    timeframe: Timeframe,
    *,
    spread: float = 0.0005,
) -> list[OHLCCandle]:
    step_minutes = timeframe.seconds // 60
    base_time = datetime(2026, 1, 5, 6, 0, tzinfo=timezone.utc)
    candles: list[OHLCCandle] = []
    prev = closes[0]
    for i, c in enumerate(closes):
        open_t = base_time + timedelta(minutes=i * step_minutes)
        hi = max(prev, c) + spread
        lo = min(prev, c) - spread
        candles.append(
            OHLCCandle(
                source_provider="deriv",
                source_type=PriceSourceType.BROKER_EXECUTABLE,
                symbol="EURUSD",
                timeframe=timeframe,
                open_time=open_t,
                close_time=open_t + timedelta(minutes=step_minutes),
                open_price=Decimal(f"{prev:.5f}"),
                high_price=Decimal(f"{hi:.5f}"),
                low_price=Decimal(f"{lo:.5f}"),
                close_price=Decimal(f"{c:.5f}"),
                tick_count=12,
                is_complete=True,
            )
        )
        prev = c
    return candles


@pytest.mark.unit
def test_strategy_manager_and_aggregator_produce_bullish_consensus_on_uptrend() -> None:
    m1_closes = [1.0800 + (i * 0.0002) + ((i ** 2) * 0.00001) for i in range(60)]
    m5_closes = [1.0750 + (i * 0.0003) + ((i ** 2) * 0.000015) for i in range(45)]
    m15_closes = [1.0700 + (i * 0.0004) + ((i ** 2) * 0.00002) for i in range(45)]

    snapshot = MarketSnapshot(
        instrument="EURUSD",
        m1_candles=_make_series(m1_closes, Timeframe.M1),
        m5_candles=_make_series(m5_closes, Timeframe.M5),
        m15_candles=_make_series(m15_closes, Timeframe.M15),
    )

    manager = StrategyManager()
    signals = manager.evaluate_all(snapshot)
    assert len(signals) == 9
    assert all(s.instrument == "EURUSD" and s.explanation for s in signals)

    aggregator = SignalAggregator(min_supporting_strategies=2, min_agreement_ratio=0.60)
    agg = aggregator.aggregate(signals, instrument="EURUSD")
    assert agg.direction == SignalDirection.CALL
    assert agg.validation_status == ValidationStatus.VALID
    assert "ema_trend" in agg.supporting_strategies
    assert "macd_momentum" in agg.supporting_strategies
    assert "multi_timeframe_confirmation" in agg.supporting_strategies
    assert 60 <= agg.recommended_expiry_seconds <= 300


@pytest.mark.unit
def test_signal_aggregator_respects_volatility_filter_veto() -> None:
    ts = datetime(2026, 1, 5, 12, 0, tzinfo=timezone.utc)
    signals = [
        StrategySignal(
            instrument="EURUSD",
            direction=SignalDirection.CALL,
            strategy_id="ema_trend",
            signal_timestamp=ts,
            expiry_recommendation=180,
            indicator_readings={},
            confidence_score=0.85,
            explanation="Strong uptrend",
            validation_status=ValidationStatus.VALID,
        ),
        StrategySignal(
            instrument="EURUSD",
            direction=SignalDirection.CALL,
            strategy_id="macd_momentum",
            signal_timestamp=ts,
            expiry_recommendation=120,
            indicator_readings={},
            confidence_score=0.75,
            explanation="Bullish MACD",
            validation_status=ValidationStatus.VALID,
        ),
        StrategySignal(
            instrument="EURUSD",
            direction=SignalDirection.NO_TRADE,
            strategy_id="volatility_filter",
            signal_timestamp=ts,
            expiry_recommendation=180,
            indicator_readings={},
            confidence_score=0.0,
            explanation="Abnormal ATR spike",
            validation_status=ValidationStatus.FILTERED_OUT,
        ),
    ]

    agg = SignalAggregator().aggregate(signals, instrument="EURUSD", timestamp=ts)
    assert agg.direction == SignalDirection.NO_TRADE
    assert agg.validation_status == ValidationStatus.FILTERED_OUT
