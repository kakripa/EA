# Hybrid AI Intelligence & Expected Value (Phase 4)

## Four-Pillar Weighted Architecture (`app/intelligence/hybrid_engine.py`)
- **Technical Analysis (`0.30`)**: Aggregates validated directional confidence across EMA, MACD, RSI, Bollinger, and Multi-Timeframe strategies.
- **Price Action (`0.25`)**: Aggregates validated Price Action, Support/Resistance, and Breakout signals.
- **Statistical Validation (`0.25`)**: Uses Wilson lower-bound confidence intervals and one-sided binomial z-tests (`app/intelligence/statistical_model.py`).
- **Calibrated Machine Learning (`0.20`)**: Evaluates Logistic Regression baseline, Random Forest, or optional LightGBM (`app/intelligence/ml_model.py`) calibrated strictly on held-out chronological validation data via `PlattScaler` (`app/intelligence/probability_calibration.py`).

## Anti-Leakage & Qualification Rules
- `FeatureEngineer` (`app/intelligence/feature_engineering.py`) computes features strictly from candles `<= t` and enforces non-overlapping chronological splits and walk-forward folds.
- `ModelRegistry` (`app/intelligence/model_registry.py`) blocks activation of uncalibrated or unvalidated models.
- `HybridIntelligenceEngine` returns `NO_TRADE` / `UNQUALIFIED` whenever validated historical evidence is insufficient.

## Payout-Adjusted Expected Value (`app/intelligence/expected_value.py`)
$$EV = S \times [p \cdot r - (1 - p)], \qquad p_{\text{break-even}} = \frac{1}{1 + r}$$
Enforces minimum quoted payout (`>= 0.75`) and applies a configurable uncertainty discount before approving positive EV.
