"""Unit tests for PriceActionAnalyzer and single-candle anti-overfitting rules."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.market_data.normalizer import OHLCCandle, PriceSourceType, Timeframe
from app.strategies.base import MarketSnapshot, SignalDirection
from app.strategies.price_action import PriceActionAnalyzer, PriceActionStrategy


def _candle(
    idx: int, o: float, h: float, l: float, c: float
) -> OHLCCandle:
    open_t = datetime(2026, 1, 5, 12, 0, tzinfo=timezone.utc) + timedelta(minutes=idx)
    return OHLCCandle(
        source_provider="deriv",
        source_type=PriceSourceType.BROKER_EXECUTABLE,
        symbol="EURUSD",
        timeframe=Timeframe.M1,
        open_time=open_t,
        close_time=open_t + timedelta(minutes=1),
        open_price=Decimal(f"{o:.5f}"),
        high_price=Decimal(f"{h:.5f}"),
        low_price=Decimal(f"{l:.5f}"),
        close_price=Decimal(f"{c:.5f}"),
        tick_count=10,
        is_complete=True,
    )


@pytest.mark.unit
def test_price_action_detects_engulfing_and_pin_bar_structures() -> None:
    analyzer = PriceActionAnalyzer()
    candles = [
        _candle(0, 1.0850, 1.0860, 1.0840, 1.0845),
        _candle(1, 1.0845, 1.0850, 1.0820, 1.0825),  # swing low
        _candle(2, 1.0825, 1.0845, 1.0822, 1.0840),
        _candle(3, 1.0840, 1.0855, 1.0835, 1.0850),  # swing high
        _candle(4, 1.0850, 1.0852, 1.0830, 1.0832),  # higher low
        _candle(5, 1.0832, 1.0860, 1.0831, 1.0858),  # higher high
        _candle(6, 1.0858, 1.0862, 1.0848, 1.0850),
        _candle(7, 1.0850, 1.0852, 1.0838, 1.0840),
        _candle(8, 1.0840, 1.0842, 1.0830, 1.0832),  # small bearish candle
        _candle(9, 1.0830, 1.0862, 1.0828, 1.0860),  # strong bullish engulfing + momentum shift
    ]
    report = analyzer.analyze(candles)
    assert report is not None
    assert report.bullish_engulfing is True
    assert report.momentum_shift == "BULLISH_SHIFT"
    assert report.higher_lows is True

    # Pin bar test at tail
    pin_candles = candles[:-1] + [
        _candle(9, 1.0850, 1.0854, 1.0810, 1.0852),  # long lower wick
    ]
    pin_report = analyzer.analyze(pin_candles)
    assert pin_report is not None
    assert pin_report.bullish_pin_bar is True
    assert pin_report.bullish_rejection is True


@pytest.mark.unit
def test_price_action_strategy_does_not_trade_isolated_single_candle_pattern() -> None:
    # Neutral/mixed background structure with only 1 bearish engulfing candle -> NO_TRADE
    candles = [
        _candle(0, 1.0840, 1.0850, 1.0830, 1.0845),
        _candle(1, 1.0845, 1.0855, 1.0835, 1.0840),
        _candle(2, 1.0840, 1.0848, 1.0832, 1.0846),
        _candle(3, 1.0846, 1.0852, 1.0838, 1.0842),
        _candle(4, 1.0842, 1.0850, 1.0836, 1.0848),
        _candle(5, 1.0848, 1.0854, 1.0840, 1.0844),
        _candle(6, 1.0844, 1.0850, 1.0838, 1.0847),
        _candle(7, 1.0847, 1.0852, 1.0840, 1.0849),
        _candle(8, 1.0849, 1.0851, 1.0845, 1.0850),
        _candle(9, 1.0851, 1.0852, 1.0846, 1.0847),
    ]
    strategy = PriceActionStrategy()
    signal = strategy.evaluate(MarketSnapshot(instrument="EURUSD", m1_candles=candles))
    assert signal.direction == SignalDirection.NO_TRADE
