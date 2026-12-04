# System Architecture

## Overview
Universal Binary Options EA separates market data ingestion, analytical intelligence, risk enforcement, broker communication, and user interface concerns into independent subsystems connected by typed contracts and an asynchronous `EventBus`.

## Priority Hierarchy
**Correctness → Safety → Reliability → Validation → Performance → Expansion**

## Implemented Subsystems (Phases 1–8)
- `app/config.py`: Pydantic `Settings` enforcing `DEMO_MODE=True`, prohibited Martingale/grid flags, bounded risk defaults, and localhost development binding.
- `app/core/state_manager.py`: Explicit 8-state operational state machine (`STOPPED`, `MONITORING`, `SIGNAL_ANALYSIS`, `DEMO_ACTIVE`, `PAUSED`, `RISK_HALTED`, `CONNECTION_ERROR`, `RECONCILIATION_REQUIRED`) with validated transitions and DB-backed audit logging.
- `app/core/event_bus.py`: Async pub/sub bus isolating subsystem failures.
- `app/core/security.py`: Fernet credential encryption (`CredentialCipher`) and `scrypt` password hashing.
- `app/monitoring/`: Rotating JSON file logs with automatic secret redaction (`logging.py`), `MetricsCollector` (`metrics.py`), and `AlertManager` (`alerts.py`).
- `app/database/`: SQLAlchemy 2.0 ORM (16 tables) supporting SQLite WAL mode initially and PostgreSQL migration later (`UserRepository`, `BrokerAccountRepository`, `MarketDataRepository`, `TradeRepository`, `SystemRepository`).
- `app/brokers/`: Abstract `BaseBrokerAdapter` (12 lifecycle operations), `BrokerRegistry`, `app/brokers/deriv/` (`DerivDemoAdapter`), and fail-closed `IMPLEMENTATION_PENDING` placeholders (`pocket_option`, `quotex`, `iq_option`, `olymp_trade` via `PendingBrokerAdapter`).
- `app/market_data/`: Canonical `TickNormalizer` (`BROKER_EXECUTABLE` vs `REFERENCE_FEED`), `CandleBuilder` (M1/M5/M15), `MarketDataQualityMonitor` (staleness, clock skew, ordering, spread, candle gaps), `ForexSessionFilter`, and resilient `MarketDataCollector`.
- `app/indicators/`: 7 independent indicators (`ema.py`, `rsi.py`, `macd.py`, `bollinger.py`, `atr.py`, `adx.py`, `stochastic.py`) with validation and insufficient-data guards.
- `app/strategies/`: `PriceActionAnalyzer`, 8+ independent strategy modules, `StrategyManager`, and `SignalAggregator` (`CALL`/`PUT`/`NO_TRADE`).
- `app/intelligence/`: Causal `FeatureEngineer`, `StatisticalValidationModel`, `LogisticRegressionBaseline` / `RandomForestModel` / optional `LightGBM`, `PlattScaler` probability calibration, `ModelRegistry`, `ExpectedValueEngine`, and 4-pillar `HybridIntelligenceEngine`.
- `backtesting/`: Strictly causal `HistoricalReplayEngine` (60s–300s expiries, latency, slippage, data quality & payout checks), `WalkForwardBacktester`, and statistical reporting (`Wilson CI`, drawdown, expiry/instrument/strategy slices).
- `app/risk/`: Fail-closed `DemoSafetyGate`, `StakeCalculator`, `DailyLimitTracker`, `CircuitBreaker`, and unified `RiskManager`.
- `app/execution/`: `OrderManager`, `ContractMonitor`, `TradeReconciler`, and `ExecutionCoordinator`.
- `app/api/`: Authenticated FastAPI REST backend (`SignedTokenService`, `SlidingWindowRateLimiter`, localhost `Origin` validation, `ControlPlaneService`).
- `app/dashboard/` & `.streamlit/config.toml`: Multi-page dark financial Streamlit UI communicating strictly via `DashboardApiClient`.
- `scripts/verify_readiness.py` & Phase 8 soak/fault-injection/security suites.
- `app/lifecycle.py` & `app/main.py`: Graceful startup/shutdown orchestration.
