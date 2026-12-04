"""Strict chronological historical replay engine for 60s–300s binary options."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Sequence
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP

from app.intelligence.expected_value import ExpectedValueEngine
from app.market_data.normalizer import OHLCCandle, Timeframe
from app.market_data.session_filter import ForexSessionFilter
from app.strategies.base import MarketSnapshot, SignalDirection, ValidationStatus
from app.strategies.signal_aggregator import AggregatedSignal, SignalAggregator
from app.strategies.strategy_manager import StrategyManager
from backtesting.models import (
    SUPPORTED_EXPIRIES,
    BacktestConfig,
    BacktestReport,
    SimulatedTradeRecord,
)
from backtesting.reporting import build_backtest_report


ProbabilityEstimator = Callable[[Sequence[OHLCCandle], AggregatedSignal], float]


def _aggregate_higher_tf(
    m1_history: Sequence[OHLCCandle],
    target_tf: Timeframe,
) -> list[OHLCCandle]:
    """Build strictly causal higher-timeframe closed candles from M1 candles <= t."""
    bucket_sec = target_tf.seconds
    grouped: dict[datetime, list[OHLCCandle]] = {}
    for c in m1_history:
        epoch = int(c.open_time.timestamp())
        b_open = datetime.fromtimestamp(epoch - (epoch % bucket_sec), tz=c.open_time.tzinfo)
        grouped.setdefault(b_open, []).append(c)

    bars_needed = bucket_sec // 60
    result: list[OHLCCandle] = []
    for b_open in sorted(grouped.keys()):
        items = grouped[b_open]
        if len(items) < bars_needed:
            # Exclude incomplete forming higher-timeframe candle to prevent lookahead
            continue
        result.append(
            OHLCCandle(
                source_provider=items[0].source_provider,
                source_type=items[0].source_type,
                symbol=items[0].symbol,
                timeframe=target_tf,
                open_time=b_open,
                close_time=b_open + timedelta(seconds=bucket_sec),
                open_price=items[0].open_price,
                high_price=max(x.high_price for x in items),
                low_price=min(x.low_price for x in items),
                close_price=items[-1].close_price,
                tick_count=sum(x.tick_count for x in items),
                is_complete=True,
                has_gap_warning=any(x.has_gap_warning for x in items),
            )
        )
    return result


class HistoricalReplayEngine:
    """Replays M1 candles bar-by-bar with zero lookahead and realistic contract rules."""

    def __init__(
        self,
        *,
        config: BacktestConfig | None = None,
        strategy_manager: StrategyManager | None = None,
        signal_aggregator: SignalAggregator | None = None,
        ev_engine: ExpectedValueEngine | None = None,
        session_filter: ForexSessionFilter | None = None,
        probability_estimator: ProbabilityEstimator | None = None,
    ) -> None:
        self.config = config or BacktestConfig()
        self.strategy_manager = strategy_manager or StrategyManager()
        self.signal_aggregator = signal_aggregator or SignalAggregator()
        self.ev_engine = ev_engine or ExpectedValueEngine(
            min_payout_rate=self.config.min_payout_rate
        )
        self.session_filter = session_filter or ForexSessionFilter()
        self.probability_estimator = probability_estimator

    def run(
        self,
        m1_candles: Sequence[OHLCCandle],
        *,
        warmup_bars: int = 50,
        forced_expiry_seconds: int | None = None,
    ) -> BacktestReport:
        """Replay ``m1_candles`` chronologically and return a complete ``BacktestReport``."""
        if forced_expiry_seconds is not None and forced_expiry_seconds not in SUPPORTED_EXPIRIES:
            raise ValueError(
                f"Expiry {forced_expiry_seconds}s unsupported; must be one of {SUPPORTED_EXPIRIES}."
            )

        ordered = sorted(m1_candles, key=lambda c: c.open_time)
        balance = self.config.initial_balance
        skipped: Counter[str] = Counter()
        trades: list[SimulatedTradeRecord] = []
        active_until: list[datetime] = []

        # Map open_time -> candle index for deterministic latency/expiry lookup
        by_close_time = {c.close_time: idx for idx, c in enumerate(ordered)}

        for idx in range(warmup_bars - 1, len(ordered) - 1):
            curr = ordered[idx]
            signal_time = curr.close_time

            # Expire settled contracts from open tracker
            active_until = [exp for exp in active_until if exp > signal_time]
            if len(active_until) >= self.config.max_simultaneous_contracts:
                skipped["max_simultaneous_contracts"] += 1
                continue

            if curr.symbol in self.config.unavailable_instruments:
                skipped["unavailable_instrument"] += 1
                continue

            if self.config.skip_low_quality_candles and (not curr.is_complete or curr.has_gap_warning):
                skipped["low_quality_data"] += 1
                continue

            if self.config.enforce_session_filter:
                sess = self.session_filter.evaluate(signal_time)
                if not sess.is_tradable:
                    skipped["session_closed_or_rollover"] += 1
                    continue

            # Strictly causal slice: only candles <= idx
            causal_m1 = ordered[: idx + 1]
            causal_m5 = _aggregate_higher_tf(causal_m1, Timeframe.M5)
            causal_m15 = _aggregate_higher_tf(causal_m1, Timeframe.M15)

            snapshot = MarketSnapshot(
                instrument=curr.symbol,
                m1_candles=causal_m1,
                m5_candles=causal_m5,
                m15_candles=causal_m15,
                timestamp=signal_time,
            )
            signals = self.strategy_manager.evaluate_all(snapshot)
            agg = self.signal_aggregator.aggregate(
                signals, instrument=curr.symbol, timestamp=signal_time
            )
            if agg.direction == SignalDirection.NO_TRADE or agg.validation_status != ValidationStatus.VALID:
                skipped["no_signal"] += 1
                continue

            expiry_sec = forced_expiry_seconds or agg.recommended_expiry_seconds
            if expiry_sec not in SUPPORTED_EXPIRIES or expiry_sec in self.config.unavailable_expiries:
                skipped["unavailable_contract_expiry"] += 1
                continue

            expiry_bars = expiry_sec // 60
            exit_idx = idx + expiry_bars
            if exit_idx >= len(ordered):
                skipped["insufficient_forward_horizon"] += 1
                continue

            payout = self.config.payout_by_expiry.get(expiry_sec, self.config.default_payout_rate)
            if payout < self.config.min_payout_rate:
                skipped["payout_below_minimum"] += 1
                continue

            est_prob = (
                self.probability_estimator(causal_m1, agg)
                if self.probability_estimator is not None
                else min(0.85, max(0.50, 0.50 + 0.30 * agg.confidence_score))
            )
            stake = (balance * self.config.stake_pct).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            if stake <= Decimal("0"):
                skipped["insufficient_balance"] += 1
                break

            ev_check = self.ev_engine.evaluate(
                stake=stake,
                payout_rate=payout,
                estimated_probability=est_prob,
            )
            if not ev_check.is_positive_ev:
                skipped["non_positive_ev"] += 1
                continue

            # Account for execution latency: if latency > 0, execute at next candle open if available
            entry_time = signal_time + timedelta(seconds=self.config.execution_latency_seconds)
            raw_entry = (
                ordered[idx + 1].open_price
                if self.config.execution_latency_seconds > 0
                else curr.close_price
            )
            slip = self.config.slippage_price
            entry_price = (
                raw_entry + slip
                if agg.direction == SignalDirection.CALL
                else raw_entry - slip
            )

            exit_candle = ordered[exit_idx]
            expiry_time = exit_candle.close_time
            exit_price = exit_candle.close_price

            if agg.direction == SignalDirection.CALL:
                if exit_price > entry_price:
                    outcome = "WIN"
                    net_pnl = (stake * payout).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)
                elif exit_price < entry_price:
                    outcome = "LOSS"
                    net_pnl = -stake
                else:
                    outcome = "TIE"
                    net_pnl = Decimal("0")
            else:
                if exit_price < entry_price:
                    outcome = "WIN"
                    net_pnl = (stake * payout).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)
                elif exit_price > entry_price:
                    outcome = "LOSS"
                    net_pnl = -stake
                else:
                    outcome = "TIE"
                    net_pnl = Decimal("0")

            balance += net_pnl
            active_until.append(expiry_time)
            trades.append(
                SimulatedTradeRecord(
                    instrument=curr.symbol,
                    source_provider=curr.source_provider,
                    direction=agg.direction.value,
                    strategy_ids=agg.supporting_strategies,
                    signal_time=signal_time,
                    entry_time=entry_time,
                    expiry_time=expiry_time,
                    expiry_seconds=expiry_sec,
                    entry_price=entry_price,
                    exit_price=exit_price,
                    stake=stake,
                    payout_rate=payout,
                    outcome=outcome,
                    net_pnl=net_pnl,
                    estimated_probability=round(est_prob, 6),
                    quoted_ev=ev_check.expected_value,
                )
            )

        _ = by_close_time
        return build_backtest_report(
            starting_balance=self.config.initial_balance,
            trades=trades,
            skipped_counts=dict(skipped),
        )
