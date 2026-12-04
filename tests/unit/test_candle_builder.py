"""Unit tests for M1, M5, and M15 OHLC candle construction and provider isolation."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

import pytest

from app.market_data.candle_builder import CandleBuilder
from app.market_data.normalizer import PriceSourceType, TickNormalizer, Timeframe


@pytest.mark.unit
def test_candle_builder_constructs_m1_m5_m15_candles_accurately() -> None:
    builder = CandleBuilder()

    # Minute 0 ticks (12:00:05, 12:00:30, 12:00:50) -> M1 bucket 12:00
    t1 = TickNormalizer.normalize(
        source_provider="deriv",
        source_type=PriceSourceType.BROKER_EXECUTABLE,
        symbol="EURUSD",
        bid="1.0800",
        ask="1.0800",
        timestamp=datetime(2026, 1, 5, 12, 0, 5, tzinfo=timezone.utc),
    )
    t2 = TickNormalizer.normalize(
        source_provider="deriv",
        source_type=PriceSourceType.BROKER_EXECUTABLE,
        symbol="EURUSD",
        bid="1.0850",
        ask="1.0850",
        timestamp=datetime(2026, 1, 5, 12, 0, 30, tzinfo=timezone.utc),
    )
    t3 = TickNormalizer.normalize(
        source_provider="deriv",
        source_type=PriceSourceType.BROKER_EXECUTABLE,
        symbol="EURUSD",
        bid="1.0780",
        ask="1.0780",
        timestamp=datetime(2026, 1, 5, 12, 0, 50, tzinfo=timezone.utc),
    )
    assert builder.process_tick(t1) == []
    assert builder.process_tick(t2) == []
    assert builder.process_tick(t3) == []

    # Tick in 12:01:02 closes M1 12:00 candle, keeps M5 & M15 open
    t4 = TickNormalizer.normalize(
        source_provider="deriv",
        source_type=PriceSourceType.BROKER_EXECUTABLE,
        symbol="EURUSD",
        bid="1.0810",
        ask="1.0810",
        timestamp=datetime(2026, 1, 5, 12, 1, 2, tzinfo=timezone.utc),
    )
    closed = builder.process_tick(t4)
    assert len(closed) == 1
    m1 = closed[0]
    assert m1.timeframe == Timeframe.M1
    assert m1.open_price == Decimal("1.0800")
    assert m1.high_price == Decimal("1.0850")
    assert m1.low_price == Decimal("1.0780")
    assert m1.close_price == Decimal("1.0780")
    assert m1.tick_count == 3
    assert m1.is_complete is True
    assert m1.has_gap_warning is False

    # Tick in 12:15:01 closes remaining M1, M5, and M15 candles
    t5 = TickNormalizer.normalize(
        source_provider="deriv",
        source_type=PriceSourceType.BROKER_EXECUTABLE,
        symbol="EURUSD",
        bid="1.0900",
        ask="1.0900",
        timestamp=datetime(2026, 1, 5, 12, 15, 1, tzinfo=timezone.utc),
    )
    closed_multi = builder.process_tick(t5)
    closed_tfs = {c.timeframe for c in closed_multi}
    assert closed_tfs == {Timeframe.M1, Timeframe.M5, Timeframe.M15}
    m15 = next(c for c in closed_multi if c.timeframe == Timeframe.M15)
    assert m15.open_price == Decimal("1.0800")
    assert m15.high_price == Decimal("1.0850")
    assert m15.low_price == Decimal("1.0780")
    assert m15.close_price == Decimal("1.0810")
    assert m15.tick_count == 4


@pytest.mark.unit
def test_candle_builder_keeps_broker_and_reference_feeds_isolated() -> None:
    builder = CandleBuilder(timeframes=(Timeframe.M1,))

    broker_tick = TickNormalizer.normalize(
        source_provider="deriv",
        source_type=PriceSourceType.BROKER_EXECUTABLE,
        symbol="EURUSD",
        bid="1.0800",
        timestamp=datetime(2026, 1, 5, 12, 0, 10, tzinfo=timezone.utc),
    )
    ref_tick = TickNormalizer.normalize(
        source_provider="reference_fx",
        source_type=PriceSourceType.REFERENCE_FEED,
        symbol="EURUSD",
        bid="1.0899",
        timestamp=datetime(2026, 1, 5, 12, 0, 20, tzinfo=timezone.utc),
    )
    builder.process_tick(broker_tick)
    builder.process_tick(ref_tick)

    broker_current = builder.get_current_candle(
        source_provider="deriv", symbol="EURUSD", timeframe=Timeframe.M1
    )
    ref_current = builder.get_current_candle(
        source_provider="reference_fx", symbol="EURUSD", timeframe=Timeframe.M1
    )
    assert broker_current is not None and ref_current is not None
    assert broker_current.close_price == Decimal("1.0800")
    assert ref_current.close_price == Decimal("1.0899")
    assert broker_current.source_type == PriceSourceType.BROKER_EXECUTABLE
    assert ref_current.source_type == PriceSourceType.REFERENCE_FEED
