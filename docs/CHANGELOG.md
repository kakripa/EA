# Changelog

## [0.9.1] - Python 3.14 Runtime & Dependency Upgrade
### Changed
- `pyproject.toml`: Updated `requires-python` to `>=3.14,<3.15`, `tool.ruff.target-version` to `"py314"`, and `tool.mypy.python_version` to `"3.14"`.
- `requirements.txt`: Bumped minimum and upper bounds (`pydantic>=2.11.0`, `cryptography>=44.0.0`, `websockets>=14.0`, `numpy>=2.2.0`, `scikit-learn>=1.6.0`, `sqlalchemy>=2.0.36`, `streamlit>=1.45.0`, `ruff>=0.11.0`, `mypy>=1.15.0`) for Python 3.14 wheel compatibility.
- Updated `README.md`, `docs/REQUIREMENTS.md`, and `docs/DEPLOYMENT.md` setup commands for Python 3.14 (`py -3.14`).

## [0.9.0] - Phase 9 Additional Broker API Research & Placeholders
### Added
- `app/brokers/pending_base.py`: Fail-closed `PendingBrokerAdapter` (`AdapterStatus.IMPLEMENTATION_PENDING`) raising `BrokerNotImplementedError`.
- `app/brokers/{pocket_option,quotex,iq_option,olymp_trade}/`: Verified-research placeholder adapters registered in `BrokerRegistry` without any unofficial reverse-engineered endpoints or browser session scraping.
- `app/lifecycle.py`: Auto-registers `IMPLEMENTATION_PENDING` broker placeholders at initialization.
- `tests/safety/test_pending_broker_placeholders.py` and updated `docs/BROKER_INTEGRATION.md` research matrix.

## [0.8.0] - Phase 8 Extended Demo Validation, Failure Recovery & Security Audit
### Added
- `scripts/verify_readiness.py`: Pre-flight operational & security verification CLI for Windows 10 and Linux deployments.
- `tests/integration/test_demo_soak_and_recovery.py`: Multi-cycle DEMO soak simulation verifying M1/M5 candle aggregation, EV gating, idempotent order accounting, and Deriv protocol execution stability.
- `tests/integration/test_failure_recovery.py`: Fault-injection recovery tests covering quote connection drops (`CONNECTION_ERROR`), uncertain execution (`RECONCILIATION_REQUIRED`), consecutive-loss cooldowns, and non-auto-restarting 3% daily loss halts (`RISK_HALTED`).
- `tests/safety/test_security_invariants.py`: Secret-redaction JSON log verification, zero live-trading API route assertions, thin dashboard isolation checks, and TLS endpoint enforcement checks.

## [0.7.0] - Phase 7 Full Risk Management, Execution Coordinator, FastAPI & Dark Dashboard
### Added
- `app/risk/`: `StakeCalculator` (flat 1% cap, no Martingale/loss multipliers), `DailyLimitTracker` (3% stop, manual reset only), `CircuitBreaker` (3 losses -> 30m cooldown, 6/hr, 1 open contract, >=75% payout), and unified `RiskManager`.
- `app/execution/`: `OrderManager` (idempotent DEMO orders), `ContractMonitor` (settlement polling), `TradeReconciler` (`RECONCILIATION_REQUIRED` lock), and `ExecutionCoordinator`.
- `app/monitoring/`: `MetricsCollector` (equity curve, win rate, profit factor, latency, system health) and `AlertManager`.
- `app/database/repositories.py`: Added `UserRepository`, `TradeRepository`, and safe account/event/audit list queries.
- `app/api/`: Authenticated localhost FastAPI backend (`SignedTokenService`, `SlidingWindowRateLimiter`, localhost `Origin` checks, `ControlPlaneService`, `/auth/*`, `/api/v1/controls/*`, `/api/v1/brokers/deriv/connect`, telemetry routes).
- `app/dashboard/` & `.streamlit/config.toml`: 8-page dark financial Streamlit UI (`Overview`, `Live Markets`, `AI Signal Centre`, `Broker Management`, `Trade History`, `Performance Analytics`, `Risk Management`, `System Health`) with persistent `DEMO MODE ONLY` banner.
- Unit and integration tests (`test_risk_manager.py`, `test_execution_coordinator.py`, `test_api_security.py`, `test_api_control_plane.py`).

## [0.6.0] - Phase 6 Deriv Demo Integration
### Added
- `app/brokers/deriv/transport.py`: TLS-validated Deriv WebSocket API v3 URL builder and correlated `WebSocketsDerivTransport` with `req_id` matching and bounded timeouts.
- `app/brokers/deriv/authentication.py`: `DerivAuthenticator` performing `authorize` and fail-closed `VRTC` virtual demo verification (rejecting `CR*`, `MF*`, `MLT*`, `MX*`, `CRW*`, or `is_virtual != 1`).
- `app/brokers/deriv/market_data.py`: `DerivMarketDataClient` for `active_symbols` (forex filtering), `contracts_for` (1–5 minute binary Rise/Fall duration discovery), and `ticks_history` (`BROKER_EXECUTABLE` feed normalization).
- `app/brokers/deriv/execution.py`: `DerivExecutionClient` for `proposal` payout quotes, idempotent `buy` submission returning `RECONCILIATION_REQUIRED` on uncertain transport errors, and `proposal_open_contract` settlement tracking.
- `app/brokers/deriv/adapter.py`: `DerivDemoAdapter` implementing all 12 `BaseBrokerAdapter` methods with encrypted/SecretStr token support and reconnect-safe reconciliation.
- Protocol-level unit and fail-closed safety tests (`tests/unit/test_deriv_adapter.py`, `tests/safety/test_deriv_demo_verification.py`).

## [0.5.0] - Phase 5 Walk-Forward Backtesting Engine
### Added
- `backtesting/models.py`: `BacktestConfig`, `SimulatedTradeRecord`, `PerformanceBucket`, `EquityPoint`, and `BacktestReport` supporting 60s, 120s, 180s, 240s, and 300s expiries.
- `backtesting/replay.py`: Strictly causal `HistoricalReplayEngine` modeling execution latency, slippage, data-quality filtering, unavailable expiries/instruments, payout floors, and EV gating.
- `backtesting/reporting.py`: Exact `Decimal` equity curve, max drawdown, realized EV, 95% Wilson score confidence intervals, and breakdowns by expiry, instrument, and strategy.
- `backtesting/walk_forward.py`: `WalkForwardBacktester` training/calibrating on past windows and evaluating strictly out-of-sample future windows.
- Unit tests (`tests/unit/test_backtesting.py`).

## [0.4.0] - Phase 4 Hybrid AI Intelligence & Expected Value
### Added
- `app/intelligence/feature_engineering.py`: Causal `FeatureEngineer`, chronological train/val/test splitter, and walk-forward fold generator.
- `app/intelligence/statistical_model.py`: `StatisticalValidationModel` using Wilson confidence bounds and one-sided binomial z-tests.
- `app/intelligence/ml_model.py`: `LogisticRegressionBaseline`, `RandomForestModel`, optional `OptionalLightGBMModel`, baseline comparisons, and walk-forward evaluation harness.
- `app/intelligence/probability_calibration.py`: `PlattScaler` logistic calibration and separate calibration evaluation (`brier_score`, `log_loss`, `ECE`, `MCE`).
- `app/intelligence/expected_value.py`: Exact `Decimal` Expected Value & break-even probability engine with uncertainty margins and payout floor.
- `app/intelligence/model_registry.py`: Versioned artifact persistence with calibration/validation activation gates.
- `app/intelligence/hybrid_engine.py`: 4-pillar `HybridIntelligenceEngine` returning `UNQUALIFIED`/`NO_TRADE` when validated historical data is insufficient.
- Unit tests (`tests/unit/test_expected_value.py`, `test_hybrid_intelligence.py`).

## [0.3.0] - Phase 3 Technical Analysis, Price Action & Strategy Engine
### Added
- `app/indicators/`: Independent modules for EMA (9/21/50), RSI (14), MACD (12/26/9), Bollinger Bands (20/2), ATR (14), ADX (14), and Stochastic (14/3/3) with shared sequence validation and insufficient-data guards.
- `app/strategies/price_action.py`: `PriceActionAnalyzer` (engulfing, pin bars, rejection candles, HH/HL/LH/LL swing structure, clustered S/R zones, breakouts, failed breakouts, momentum shifts), `PriceActionStrategy`, and `SupportResistanceStrategy`.
- `app/strategies/`: `EMATrendStrategy`, `MACDMomentumStrategy`, `RSIReversalStrategy`, `BollingerBandStrategy`, `BreakoutStrategy`, `VolatilityFilterStrategy`, `MultiTimeframeConfirmationStrategy`, `StrategyManager`, and `SignalAggregator`.
- Unit tests (`tests/unit/test_indicators.py`, `test_price_action.py`, `test_strategies.py`).

## [0.2.0] - Phase 2 Market Data Infrastructure
### Added
- `app/market_data/candle_builder.py`: Multi-timeframe `CandleBuilder` constructing M1, M5, and M15 OHLC candles independently per `(source_provider, symbol)` with gap flags and expiration flushing.
- `app/market_data/data_quality.py`: `MarketDataQualityMonitor` validating monotonic timestamps, clock skew, feed staleness, spread ratios, and candle continuity gaps.
- `app/market_data/session_filter.py`: `ForexSessionFilter` classifying Sydney, Tokyo, London, New York, London/NY overlap, weekend closures, and daily rollover windows.
- `app/market_data/collector.py`: Resilient async `MarketDataCollector` with backfill, quality alerting, bounded exponential backoff reconnection, and `EventBus` broadcasting.
- `app/database/repositories.py`: Added `MarketDataRepository` for tick persistence, idempotent candle upserts, and chronological candle queries.
- Unit and integration tests for Phase 2 (`test_candle_builder.py`, `test_data_quality.py`, `test_session_filter.py`, `test_market_data_collector.py`, `test_market_data_persistence.py`).

## [0.1.0] - Phase 1 Foundation
### Added
- Modular project directory layout (`app/`, `tests/`, `docs/`, `scripts/`, `config/`, `ai_models/`, `backtesting/`, `datasets/`).
- Pydantic v2 configuration validation (`app/config.py`) locking `DEMO_MODE=True` and disabling Martingale/grid/stake-doubling.
- Operational 8-state machine (`app/core/state_manager.py`) and async `EventBus` (`app/core/event_bus.py`).
- Rotating JSON file & console logging with secret redaction (`app/monitoring/logging.py`).
- Fernet credential encryption and `scrypt` password hashing (`app/core/security.py`).
- Complete 16-table SQLAlchemy 2.0 ORM schema (`app/database/models.py`) and SQLite WAL/FK connection manager (`app/database/connection.py`).
- Universal `BaseBrokerAdapter` interface & `BrokerRegistry` (`app/brokers/`).
- Canonical `MarketTick` & `OHLCCandle` normalizer (`app/market_data/normalizer.py`).
- Multi-layer fail-closed `DemoSafetyGate` (`app/risk/safety_gate.py`).
- Phase 1 unit & safety Pytest suites, setup scripts (`scripts/init_db.py`, `scripts/generate_key.py`), `README.md`, and `docs/`.
