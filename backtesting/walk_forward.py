"""Walk-forward out-of-sample backtester combining ML training and replay."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from app.intelligence.feature_engineering import FeatureEngineer, split_chronological
from app.intelligence.ml_model import (
    BaseMLModel,
    LogisticRegressionBaseline,
    train_and_evaluate_chronological,
)
from app.intelligence.probability_calibration import PlattScaler
from app.market_data.normalizer import OHLCCandle
from app.strategies.base import SignalDirection
from app.strategies.signal_aggregator import AggregatedSignal
from backtesting.models import BacktestConfig, BacktestReport
from backtesting.replay import HistoricalReplayEngine


@dataclass(frozen=True, slots=True)
class WalkForwardFoldResult:
    """Independent out-of-sample replay report for one walk-forward window."""

    fold_index: int
    train_candles: int
    test_candles: int
    ml_validation_accuracy: float
    out_of_sample_report: BacktestReport


class WalkForwardBacktester:
    """Trains/calibrates models on past windows and replays only unseen future windows."""

    def __init__(
        self,
        *,
        config: BacktestConfig | None = None,
        model_factory: Callable[[], BaseMLModel] | None = None,
    ) -> None:
        self.config = config or BacktestConfig()
        self.model_factory = model_factory or LogisticRegressionBaseline
        self.feature_engineer = FeatureEngineer()

    def run(
        self,
        m1_candles: Sequence[OHLCCandle],
        *,
        train_bars: int = 160,
        test_bars: int = 80,
        step_bars: int | None = None,
        horizon_bars: int = 3,
    ) -> list[WalkForwardFoldResult]:
        """Execute rolling walk-forward training + strictly out-of-sample backtesting."""
        ordered = sorted(m1_candles, key=lambda c: c.open_time)
        step = step_bars or test_bars
        results: list[WalkForwardFoldResult] = []
        fold_idx = 0
        start = 0

        while start + train_bars + test_bars <= len(ordered):
            train_slice = ordered[start : start + train_bars]
            # Include 50-bar causal warmup prefix from end of train_slice for indicator stability;
            # replay only evaluates trades inside test_slice (>= warmup_bars=50).
            warmup_prefix = train_slice[-50:]
            test_slice = ordered[start + train_bars : start + train_bars + test_bars]
            replay_window = list(warmup_prefix) + list(test_slice)

            samples = self.feature_engineer.build_chronological_dataset(
                train_slice, horizon_bars=horizon_bars, warmup_bars=50
            )
            if len(samples) < 40:
                start += step
                continue

            splits = split_chronological(samples, train_ratio=0.60, val_ratio=0.20)
            model, calibrator, eval_rep = train_and_evaluate_chronological(
                model=self.model_factory(), splits=splits
            )

            def _estimator(
                causal_candles: Sequence[OHLCCandle],
                agg: AggregatedSignal,
                _model: BaseMLModel = model,
                _cal: PlattScaler = calibrator,
            ) -> float:
                fv = self.feature_engineer.extract(causal_candles)
                if fv is None:
                    return 0.50
                raw_up = _model.predict_raw_proba([fv.features])[0]
                cal_up = _cal.calibrate(raw_up)
                p_ml = cal_up if agg.direction == SignalDirection.CALL else (1.0 - cal_up)
                p_strat = min(0.85, 0.50 + 0.30 * agg.confidence_score)
                return (0.65 * p_strat) + (0.35 * p_ml)

            replay = HistoricalReplayEngine(
                config=self.config,
                probability_estimator=_estimator,
            )
            oos_report = replay.run(replay_window, warmup_bars=len(warmup_prefix) + 1)

            results.append(
                WalkForwardFoldResult(
                    fold_index=fold_idx,
                    train_candles=len(train_slice),
                    test_candles=len(test_slice),
                    ml_validation_accuracy=eval_rep.ml_accuracy,
                    out_of_sample_report=oos_report,
                )
            )
            fold_idx += 1
            start += step

        return results
