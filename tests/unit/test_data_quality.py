"""Unit tests for MarketDataQualityMonitor timestamp, staleness, and gap checks."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.core.exceptions import MarketDataError
from app.market_data.data_quality import MarketDataQualityMonitor, QualitySeverity
from app.market_data.normalizer import OHLCCandle, PriceSourceType, TickNormalizer, Timeframe


@pytest.mark.unit
def test_quality_monitor_rejects_future_and_out_of_order_ticks() -> None:
    monitor = MarketDataQualityMonitor(stale_threshold_seconds=10.0, max_clock_skew_seconds=2.0)
    now = datetime(2026, 1, 5, 12, 0, 10, tzinfo=timezone.utc)

    future_tick = TickNormalizer.normalize(
        source_provider="deriv",
        source_type=PriceSourceType.BROKER_EXECUTABLE,
        symbol="EURUSD",
        bid="1.0800",
        timestamp=now + timedelta(seconds=10),
    )
    with pytest.raises(MarketDataError):
        monitor.validate_tick(future_tick, now_utc=now)

    valid_tick = TickNormalizer.normalize(
        source_provider="deriv",
        source_type=PriceSourceType.BROKER_EXECUTABLE,
        symbol="EURUSD",
        bid="1.0800",
        timestamp=now,
    )
    assert monitor.validate_tick(valid_tick, now_utc=now) == []

    older_tick = TickNormalizer.normalize(
        source_provider="deriv",
        source_type=PriceSourceType.BROKER_EXECUTABLE,
        symbol="EURUSD",
        bid="1.0801",
        timestamp=now - timedelta(seconds=5),
    )
    with pytest.raises(MarketDataError):
        monitor.validate_tick(older_tick, now_utc=now)


@pytest.mark.unit
def test_quality_monitor_flags_staleness_wide_spread_and_candle_gaps() -> None:
    monitor = MarketDataQualityMonitor(
        stale_threshold_seconds=10.0,
        max_spread_ratio=Decimal("0.002"),
    )
    now = datetime(2026, 1, 5, 12, 0, 30, tzinfo=timezone.utc)

    missing_issue = monitor.check_staleness(source_provider="deriv", symbol="EURUSD", now_utc=now)
    assert missing_issue is not None
    assert missing_issue.code == "MISSING_MARKET_DATA"
    assert missing_issue.severity == QualitySeverity.CRITICAL

    wide_stale_tick = TickNormalizer.normalize(
        source_provider="deriv",
        source_type=PriceSourceType.BROKER_EXECUTABLE,
        symbol="EURUSD",
        bid="1.0000",
        ask="1.0100",
        timestamp=now - timedelta(seconds=20),
        received_at=now - timedelta(seconds=20),
    )
    issues = monitor.validate_tick(wide_stale_tick, now_utc=now)
    codes = {i.code for i in issues}
    assert codes == {"STALE_TICK", "WIDE_SPREAD"}

    stale_feed = monitor.check_staleness(source_provider="deriv", symbol="EURUSD", now_utc=now)
    assert stale_feed is not None and stale_feed.code == "FEED_STALE"

    c1 = OHLCCandle(
        source_provider="deriv",
        source_type=PriceSourceType.BROKER_EXECUTABLE,
        symbol="EURUSD",
        timeframe=Timeframe.M1,
        open_time=datetime(2026, 1, 5, 12, 0, 0, tzinfo=timezone.utc),
        close_time=datetime(2026, 1, 5, 12, 1, 0, tzinfo=timezone.utc),
        open_price=Decimal("1.0800"),
        high_price=Decimal("1.0810"),
        low_price=Decimal("1.0790"),
        close_price=Decimal("1.0805"),
        tick_count=5,
        is_complete=True,
    )
    c2_with_gap = OHLCCandle(
        source_provider="deriv",
        source_type=PriceSourceType.BROKER_EXECUTABLE,
        symbol="EURUSD",
        timeframe=Timeframe.M1,
        open_time=datetime(2026, 1, 5, 12, 3, 0, tzinfo=timezone.utc),
        close_time=datetime(2026, 1, 5, 12, 4, 0, tzinfo=timezone.utc),
        open_price=Decimal("1.0805"),
        high_price=Decimal("1.0815"),
        low_price=Decimal("1.0800"),
        close_price=Decimal("1.0812"),
        tick_count=4,
        is_complete=True,
    )
    assert monitor.check_candle_continuity(c1) is None
    gap_issue = monitor.check_candle_continuity(c2_with_gap)
    assert gap_issue is not None
    assert gap_issue.code == "CANDLE_GAP_DETECTED"
    assert gap_issue.metadata["missing_bars"] == 2
