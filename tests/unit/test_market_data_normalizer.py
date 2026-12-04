"""Unit tests for MarketData normalization and source separation."""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.core.exceptions import MarketDataError
from app.market_data.normalizer import PriceSourceType, TickNormalizer, Timeframe


@pytest.mark.unit
def test_tick_normalizer_separates_source_types_and_computes_mid() -> None:
    tick = TickNormalizer.normalize(
        source_provider="deriv",
        source_type=PriceSourceType.BROKER_EXECUTABLE,
        symbol="eurusd",
        bid="1.08500",
        ask="1.08520",
        timestamp=1700000000,
    )
    assert tick.symbol == "EURUSD"
    assert tick.source_type == PriceSourceType.BROKER_EXECUTABLE
    assert tick.mid == Decimal("1.08510")
    assert tick.tick_timestamp.tzinfo is not None


@pytest.mark.unit
def test_tick_normalizer_rejects_inverted_spread_and_non_positive_price() -> None:
    with pytest.raises(MarketDataError):
        TickNormalizer.normalize(
            source_provider="deriv",
            source_type=PriceSourceType.BROKER_EXECUTABLE,
            symbol="EURUSD",
            bid="1.08550",
            ask="1.08500",
            timestamp=1700000000,
        )
    with pytest.raises(MarketDataError):
        TickNormalizer.normalize(
            source_provider="deriv",
            source_type=PriceSourceType.REFERENCE_FEED,
            symbol="EURUSD",
            bid="0",
            timestamp=1700000000,
        )


@pytest.mark.unit
def test_timeframe_durations() -> None:
    assert Timeframe.M1.seconds == 60
    assert Timeframe.M5.seconds == 300
    assert Timeframe.M15.seconds == 900
