"""Unit tests for MarketDataCollector reconnection, backfill, and event dispatch."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import pytest

from app.core.event_bus import Event, EventBus
from app.core.exceptions import BrokerConnectionError
from app.market_data.collector import MarketDataCollector
from app.market_data.normalizer import PriceSourceType, Timeframe


class _FlakyFeedProvider:
    """In-memory test feed that simulates transient failures and historical ticks."""

    def __init__(self, *, fail_connect_times: int = 0) -> None:
        self.fail_connect_times = fail_connect_times
        self.connect_calls = 0
        self.disconnected = False
        self.ticks_by_symbol: dict[str, list[dict[str, Any]]] = {}

    async def connect(self) -> None:
        self.connect_calls += 1
        if self.connect_calls <= self.fail_connect_times:
            raise ConnectionError("Simulated transient WebSocket drop")

    async def get_market_data(self, symbol: str, count: int = 100) -> list[dict[str, Any]]:
        return self.ticks_by_symbol.get(symbol, [])[:count]

    async def disconnect(self) -> None:
        self.disconnected = True


@pytest.mark.unit
@pytest.mark.asyncio
async def test_collector_recovers_from_transient_disconnect_and_builds_candles() -> None:
    bus = EventBus()
    closed_events: list[Event] = []

    async def on_candle_closed(event: Event) -> None:
        closed_events.append(event)

    bus.subscribe("market.candle.closed", on_candle_closed)

    provider = _FlakyFeedProvider(fail_connect_times=2)
    provider.ticks_by_symbol["EURUSD"] = [
        {"bid": "1.0800", "ask": "1.0802", "timestamp": datetime(2026, 1, 5, 12, 0, 10, tzinfo=timezone.utc)},
        {"bid": "1.0810", "ask": "1.0812", "timestamp": datetime(2026, 1, 5, 12, 1, 5, tzinfo=timezone.utc)},
    ]

    collector = MarketDataCollector(
        feed_provider=provider,
        source_provider="deriv",
        source_type=PriceSourceType.BROKER_EXECUTABLE,
        symbols=["EURUSD"],
        event_bus=bus,
        reconnect_base_delay_sec=0.01,
        reconnect_max_delay_sec=0.02,
        max_reconnect_attempts=4,
    )

    ingested = await collector.backfill_history("EURUSD", count=10)
    assert ingested == 2
    assert provider.connect_calls == 3
    assert collector.is_connected is True

    m1_closed = collector.candle_builder.get_closed_candles(
        source_provider="deriv", symbol="EURUSD", timeframe=Timeframe.M1
    )
    assert len(m1_closed) == 1
    await collector.disconnect_safe()
    assert provider.disconnected is True


@pytest.mark.unit
@pytest.mark.asyncio
async def test_collector_raises_after_exhausting_reconnect_attempts() -> None:
    bus = EventBus()
    provider = _FlakyFeedProvider(fail_connect_times=10)
    collector = MarketDataCollector(
        feed_provider=provider,
        source_provider="deriv",
        source_type=PriceSourceType.BROKER_EXECUTABLE,
        symbols=["EURUSD"],
        event_bus=bus,
        reconnect_base_delay_sec=0.01,
        reconnect_max_delay_sec=0.01,
        max_reconnect_attempts=3,
    )

    with pytest.raises(BrokerConnectionError):
        await collector.connect_safe()
    assert provider.connect_calls == 3
