"""Unit tests for historical replay and walk-forward backtesting."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import math

import pytest

from app.market_data.normalizer import OHLCCandle, PriceSourceType, Timeframe
from backtesting.models import SUPPORTED_EXPIRIES, BacktestConfig
from backtesting.replay import HistoricalReplayEngine
from backtesting.reporting import format_report_summary
from backtesting.walk_forward import WalkForwardBacktester


def _make_wave_m1(
    count: int = 240,
    *,
    mark_gap_indices: set[int] | None = None,
) -> list[OHLCCandle]:
    base = datetime(2026, 1, 5, 8, 0, tzinfo=timezone.utc)
    gap_set = mark_gap_indices or set()
    candles: list[OHLCCandle] = []
    prev = 1.0800
    for i in range(count):
        close = 1.0800 + 0.0040 * math.sin(i / 10.0) + (i * 0.00008)
        hi = max(prev, close) + 0.0004
        lo = min(prev, close) - 0.0004
        t0 = base + timedelta(minutes=i)
        candles.append(
            OHLCCandle(
                source_provider="deriv",
                source_type=PriceSourceType.BROKER_EXECUTABLE,
                symbol="EURUSD",
                timeframe=Timeframe.M1,
                open_time=t0,
                close_time=t0 + timedelta(minutes=1),
                open_price=Decimal(f"{prev:.5f}"),
                high_price=Decimal(f"{hi:.5f}"),
                low_price=Decimal(f"{lo:.5f}"),
                close_price=Decimal(f"{close:.5f}"),
                tick_count=12,
                is_complete=True,
                has_gap_warning=(i in gap_set),
            )
        )
        prev = close
    return candles


@pytest.mark.unit
@pytest.mark.parametrize("expiry", SUPPORTED_EXPIRIES)
def test_replay_supports_all_1_to_5_minute_expiries(expiry: int) -> None:
    candles = _make_wave_m1(180)
    engine = HistoricalReplayEngine(
        config=BacktestConfig(
            initial_balance=Decimal("10000.00"),
            default_payout_rate=Decimal("0.82"),
            execution_latency_seconds=1,
        )
    )
    report = engine.run(candles, warmup_bars=50, forced_expiry_seconds=expiry)
    assert report.starting_balance == Decimal("10000.00")
    assert 0.0 <= report.win_rate <= 1.0
    assert 0.0 <= report.max_drawdown_pct <= 1.0
    if report.total_trades > 0:
        assert expiry in report.by_expiry
        assert "EURUSD" in report.by_instrument
        assert report.win_rate_ci_95[0] <= report.win_rate <= report.win_rate_ci_95[1]
        assert "Backtest Summary" in format_report_summary(report)


@pytest.mark.unit
def test_replay_is_strictly_causal_and_skips_bad_data_and_unavailable_expiries() -> None:
    candles = _make_wave_m1(140, mark_gap_indices={60, 61, 62})
    engine = HistoricalReplayEngine(
        config=BacktestConfig(
            skip_low_quality_candles=True,
            unavailable_expiries=frozenset({180}),
        )
    )
    report_a = engine.run(candles, warmup_bars=50, forced_expiry_seconds=180)
    assert report_a.total_trades == 0
    assert report_a.skipped_counts.get("low_quality_data", 0) >= 3
    assert report_a.skipped_counts.get("unavailable_contract_expiry", 0) >= 1

    # Mutate far-future candles (>= index 120) and verify earlier decisions <= index 110 are identical
    engine_60 = HistoricalReplayEngine(config=BacktestConfig(default_payout_rate=Decimal("0.82")))
    rep_1 = engine_60.run(candles[:115], warmup_bars=50, forced_expiry_seconds=60)

    altered = list(candles[:115]) + _make_wave_m1(40)
    # Shift timestamps on appended block to stay chronological
    last_t = candles[114].open_time
    shifted = []
    for offset, c in enumerate(altered[115:], start=1):
        t0 = last_t + timedelta(minutes=offset)
        shifted.append(
            OHLCCandle(
                c.source_provider,
                c.source_type,
                c.symbol,
                c.timeframe,
                t0,
                t0 + timedelta(minutes=1),
                c.open_price * Decimal("2"),
                c.high_price * Decimal("2"),
                c.low_price * Decimal("2"),
                c.close_price * Decimal("2"),
                c.tick_count,
                True,
            )
        )
    rep_2 = engine_60.run(list(candles[:115]) + shifted, warmup_bars=50, forced_expiry_seconds=60)
    earlier_1 = [t for t in rep_1.trades if t.signal_time <= candles[105].close_time]
    earlier_2 = [t for t in rep_2.trades if t.signal_time <= candles[105].close_time]
    assert earlier_1 == earlier_2


@pytest.mark.unit
def test_walk_forward_backtester_produces_independent_fold_reports() -> None:
    candles = _make_wave_m1(260)
    wf = WalkForwardBacktester(config=BacktestConfig(default_payout_rate=Decimal("0.82")))
    folds = wf.run(candles, train_bars=140, test_bars=60, step_bars=60, horizon_bars=3)
    assert len(folds) == 2
    for fold in folds:
        assert fold.train_candles == 140
        assert fold.test_candles == 60
        assert 0.0 <= fold.ml_validation_accuracy <= 1.0
        assert fold.out_of_sample_report.starting_balance == Decimal("10000.00")
