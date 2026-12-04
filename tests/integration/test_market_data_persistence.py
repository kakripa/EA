"""Integration tests verifying MarketDataCollector + SQLite persistence."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

import pytest

from app.core.event_bus import EventBus
from app.database.connection import DatabaseManager
from app.database.repositories import MarketDataRepository
from app.market_data.collector import MarketDataCollector
from app.market_data.normalizer import PriceSourceType, Timeframe


class _InMemoryMarketFeed:
    def __init__(self, ticks: list[dict[str, Any]]) -> None:
        self._ticks = ticks

    async def connect(self) -> None:
        return None

    async def get_market_data(self, symbol: str, count: int = 100) -> list[dict[str, Any]]:
        return self._ticks[:count]

    async def disconnect(self) -> None:
        return None


@pytest.mark.integration
@pytest.mark.asyncio
async def test_market_data_persists_ticks_and_m1_candles_to_sqlite(
    db_manager: DatabaseManager,
) -> None:
    ticks = [
        {
            "bid": "1.0800",
            "ask": "1.0802",
            "timestamp": datetime(2026, 1, 5, 12, 0, 10, tzinfo=timezone.utc),
        },
        {
            "bid": "1.0820",
            "ask": "1.0822",
            "timestamp": datetime(2026, 1, 5, 12, 0, 40, tzinfo=timezone.utc),
        },
        {
            "bid": "1.0815",
            "ask": "1.0817",
            "timestamp": datetime(2026, 1, 5, 12, 1, 5, tzinfo=timezone.utc),
        },
    ]
    collector = MarketDataCollector(
        feed_provider=_InMemoryMarketFeed(ticks),
        source_provider="deriv",
        source_type=PriceSourceType.BROKER_EXECUTABLE,
        symbols=["EURUSD"],
        event_bus=EventBus(),
        db_manager=db_manager,
    )

    count = await collector.backfill_history("EURUSD", count=10)
    assert count == 3

    with db_manager.session_scope() as session:
        repo = MarketDataRepository(session)
        latest_tick = repo.get_latest_tick(source_provider="deriv", symbol="EURUSD")
        m1_candles = repo.get_candles(
            source_provider="deriv", symbol="EURUSD", timeframe=Timeframe.M1
        )
        assert latest_tick is not None
        assert latest_tick.mid == Decimal("1.0816")
        assert len(m1_candles) == 1
        assert m1_candles[0].open_price == Decimal("1.0801")
        assert m1_candles[0].high_price == Decimal("1.0821")
        assert m1_candles[0].close_price == Decimal("1.0821")
        assert m1_candles[0].tick_count == 2
