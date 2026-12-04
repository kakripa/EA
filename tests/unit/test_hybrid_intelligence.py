"""Unit tests for causal features, ML training/calibration, registry, and Hybrid AI."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import math
from pathlib import Path

import pytest

from app.intelligence.feature_engineering import (
    FeatureEngineer,
    generate_walk_forward_folds,
    split_chronological,
)
from app.intelligence.hybrid_engine import (
    HybridIntelligenceEngine,
    HybridWeights,
    PredictionValidationStatus,
)
from app.intelligence.ml_model import (
    LogisticRegressionBaseline,
    RandomForestModel,
    run_walk_forward_evaluation,
    train_and_evaluate_chronological,
)
from app.intelligence.model_registry import ModelRegistry
from app.intelligence.probability_calibration import PlattScaler, evaluate_calibration
from app.intelligence.statistical_model import StatisticalValidationModel
from app.market_data.normalizer import OHLCCandle, PriceSourceType, Timeframe
from app.strategies.base import SignalDirection, StrategySignal, ValidationStatus
from app.strategies.signal_aggregator import AggregatedSignal


def _make_wave_candles(count: int = 240) -> list[OHLCCandle]:
    base = datetime(2026, 1, 5, 0, 0, tzinfo=timezone.utc)
    candles: list[OHLCCandle] = []
    prev_close = 1.0800
    for i in range(count):
        close = 1.0800 + 0.0030 * math.sin(i / 8.0) + (i * 0.00003)
        hi = max(prev_close, close) + 0.0004
        lo = min(prev_close, close) - 0.0004
        t0 = base + timedelta(minutes=i)
        candles.append(
            OHLCCandle(
                source_provider="deriv",
                source_type=PriceSourceType.BROKER_EXECUTABLE,
                symbol="EURUSD",
                timeframe=Timeframe.M1,
                open_time=t0,
                close_time=t0 + timedelta(minutes=1),
                open_price=Decimal(f"{prev_close:.5f}"),
                high_price=Decimal(f"{hi:.5f}"),
                low_price=Decimal(f"{lo:.5f}"),
                close_price=Decimal(f"{close:.5f}"),
                tick_count=10,
                is_complete=True,
            )
        )
        prev_close = close
    return candles


@pytest.mark.unit
def test_chronological_splits_and_walk_forward_prevent_leakage() -> None:
    candles = _make_wave_candles(220)
    fe = FeatureEngineer()
    samples = fe.build_chronological_dataset(candles, horizon_bars=3, warmup_bars=50)
    assert len(samples) >= 150

    splits = split_chronological(samples, train_ratio=0.6, val_ratio=0.2)
    assert splits.train[-1].timestamp < splits.validation[0].timestamp
    assert splits.validation[-1].timestamp < splits.test[0].timestamp

    folds = generate_walk_forward_folds(samples, train_size=80, val_size=30, test_size=30, step_size=20)
    assert len(folds) >= 2
    for fold in folds:
        assert fold.train[-1].timestamp < fold.validation[0].timestamp
        assert fold.validation[-1].timestamp < fold.test[0].timestamp


@pytest.mark.unit
def test_ml_training_calibration_and_model_registry(tmp_path: Path) -> None:
    candles = _make_wave_candles(220)
    samples = FeatureEngineer().build_chronological_dataset(candles, horizon_bars=3)
    splits = split_chronological(samples, train_ratio=0.6, val_ratio=0.2)

    lr_model, lr_cal, lr_report = train_and_evaluate_chronological(
        model=LogisticRegressionBaseline(), splits=splits
    )
    assert lr_cal.is_fitted is True
    assert 0.0 <= lr_report.ml_accuracy <= 1.0
    assert lr_report.calibration.brier_score >= 0.0

    rf_reports = run_walk_forward_evaluation(
        model_factory=lambda: RandomForestModel(n_estimators=15),
        folds=generate_walk_forward_folds(samples, train_size=80, val_size=30, test_size=30),
    )
    assert len(rf_reports) >= 1

    # ModelRegistry round-trip
    registry = ModelRegistry(models_dir=tmp_path / "ai_models")
    artifact = registry.save_model(
        version_tag="lr_v1",
        model=lr_model,
        calibrator=lr_cal,
        evaluation=lr_report,
        activate=False,
    )
    loaded_model, loaded_cal, loaded_meta = registry.load_model("lr_v1")
    assert loaded_meta.version_tag == artifact.version_tag
    assert loaded_cal.is_fitted is True
    assert len(loaded_model.predict_raw_proba([splits.test[0].features])) == 1


@pytest.mark.unit
def test_statistical_model_and_hybrid_engine_unqualified_vs_qualified() -> None:
    stat = StatisticalValidationModel(min_samples=30)
    unqualified = stat.evaluate_outcomes([1, 0, 1, 1, 0])
    assert unqualified.is_qualified is False

    qualified = stat.evaluate_outcomes([1] * 26 + [0] * 14)
    assert qualified.is_qualified is True
    assert qualified.wilson_lower_bound > 0.45

    candles = _make_wave_candles(220)
    fe = FeatureEngineer()
    fv = fe.extract(candles)
    assert fv is not None

    ts = candles[-1].close_time
    agg = AggregatedSignal(
        instrument="EURUSD",
        direction=SignalDirection.CALL,
        signal_timestamp=ts,
        recommended_expiry_seconds=180,
        confidence_score=0.78,
        strategy_agreement=0.80,
        supporting_strategies=("ema_trend", "macd_momentum"),
        opposing_strategies=(),
        validation_status=ValidationStatus.VALID,
        explanation="Bullish consensus",
        individual_signals=(
            StrategySignal("EURUSD", SignalDirection.CALL, "ema_trend", ts, 180, {}, 0.85, "Up", ValidationStatus.VALID),
            StrategySignal("EURUSD", SignalDirection.CALL, "price_action", ts, 180, {}, 0.75, "Bull PA", ValidationStatus.VALID),
        ),
    )

    # 1. Untrained / insufficient history -> must return UNQUALIFIED / NO_TRADE
    untrained_engine = HybridIntelligenceEngine(weights=HybridWeights())
    pred_unq = untrained_engine.predict(
        aggregated_signal=agg,
        feature_vector=fv,
        historical_outcomes=[1, 0, 1],
    )
    assert pred_unq.predicted_direction == SignalDirection.NO_TRADE
    assert pred_unq.validation_status == PredictionValidationStatus.UNQUALIFIED

    # 2. Trained & validated model + qualified statistical history -> evaluates cleanly
    samples = fe.build_chronological_dataset(candles, horizon_bars=3)
    splits = split_chronological(samples)
    model, cal, _ = train_and_evaluate_chronological(
        model=LogisticRegressionBaseline(), splits=splits
    )
    trained_engine = HybridIntelligenceEngine(
        weights=HybridWeights(),
        statistical_model=stat,
        ml_model=model,
        calibrator=cal,
        model_version="lr_v1",
        is_model_validated=True,
        min_probability_threshold=0.52,
    )
    pred = trained_engine.predict(
        aggregated_signal=agg,
        feature_vector=fv,
        historical_outcomes=[1] * 28 + [0] * 12,
    )
    assert pred.model_version == "lr_v1"
    assert 0.05 <= pred.estimated_probability <= 0.95
    assert "p_technical" in pred.supporting_features
    assert "p_ml_calibrated" in pred.supporting_features


@pytest.mark.unit
def test_calibration_evaluation_metrics() -> None:
    probs = [0.2] * 5 + [0.8] * 5
    labels = [1, 0, 0, 0, 0] + [1, 1, 1, 1, 0]
    report = evaluate_calibration(probs, labels, num_bins=5)
    assert report.sample_count == 10
    assert report.expected_calibration_error == 0.0
    assert report.is_well_calibrated is True

    scaler = PlattScaler().fit(probs, labels)
    assert 0.0 < scaler.calibrate(0.85) < 1.0
