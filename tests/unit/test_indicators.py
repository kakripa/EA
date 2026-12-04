"""Unit tests for all 7 independent technical indicator modules."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.indicators.adx import calculate_adx
from app.indicators.atr import calculate_atr
from app.indicators.bollinger import calculate_bollinger_bands
from app.indicators.ema import calculate_ema, calculate_ema_bundle
from app.indicators.macd import calculate_macd
from app.indicators.rsi import calculate_rsi
from app.indicators.stochastic import calculate_stochastic
from app.market_data.normalizer import OHLCCandle, PriceSourceType, Timeframe


def _make_candles(closes: list[float], *, spread: float = 0.0010) -> list[OHLCCandle]:
    base_time = datetime(2026, 1, 5, 10, 0, tzinfo=timezone.utc)
    candles: list[OHLCCandle] = []
    prev_close = closes[0]
    for i, c in enumerate(closes):
        open_t = base_time + timedelta(minutes=i)
        o = prev_close
        hi = max(o, c) + spread
        lo = min(o, c) - spread
        candles.append(
            OHLCCandle(
                source_provider="deriv",
                source_type=PriceSourceType.BROKER_EXECUTABLE,
                symbol="EURUSD",
                timeframe=Timeframe.M1,
                open_time=open_t,
                close_time=open_t + timedelta(minutes=1),
                open_price=Decimal(f"{o:.5f}"),
                high_price=Decimal(f"{hi:.5f}"),
                low_price=Decimal(f"{lo:.5f}"),
                close_price=Decimal(f"{c:.5f}"),
                tick_count=10,
                is_complete=True,
            )
        )
        prev_close = c
    return candles


@pytest.mark.unit
def test_indicators_handle_insufficient_data_gracefully() -> None:
    short = _make_candles([1.0800, 1.0805, 1.0810])
    assert calculate_ema(short, period=9).is_valid is False
    assert calculate_ema_bundle(short).is_valid is False
    assert calculate_rsi(short).is_valid is False
    assert calculate_macd(short).is_valid is False
    assert calculate_bollinger_bands(short).is_valid is False
    assert calculate_atr(short).is_valid is False
    assert calculate_adx(short).is_valid is False
    assert calculate_stochastic(short).is_valid is False


@pytest.mark.unit
def test_all_seven_indicators_compute_valid_readings_on_trending_series() -> None:
    closes = [1.0800 + (i * 0.0005) for i in range(60)]
    candles = _make_candles(closes)

    ema_bundle = calculate_ema_bundle(candles)
    assert ema_bundle.is_valid is True
    assert ema_bundle.values["ema_9"] > ema_bundle.values["ema_21"] > ema_bundle.values["ema_50"]

    rsi = calculate_rsi(candles)
    assert rsi.is_valid is True
    assert rsi.values["rsi"] > 70.0

    macd = calculate_macd(candles)
    assert macd.is_valid is True
    assert macd.values["macd_line"] > 0.0

    bb = calculate_bollinger_bands(candles)
    assert bb.is_valid is True
    assert bb.values["upper"] > bb.values["middle"] > bb.values["lower"]

    atr = calculate_atr(candles)
    assert atr.is_valid is True
    assert atr.values["atr"] > 0.0

    adx = calculate_adx(candles)
    assert adx.is_valid is True
    assert adx.values["adx"] > 20.0
    assert adx.values["plus_di"] > adx.values["minus_di"]

    stoch = calculate_stochastic(candles)
    assert stoch.is_valid is True
    assert 0.0 <= stoch.values["percent_k"] <= 100.0
    assert 0.0 <= stoch.values["percent_d"] <= 100.0


@pytest.mark.unit
def test_non_chronological_candles_raise_value_error() -> None:
    candles = _make_candles([1.0800, 1.0810, 1.0820])
    bad_order = [candles[0], candles[2], candles[1]]
    with pytest.raises(ValueError):
        calculate_ema(bad_order, period=2)
