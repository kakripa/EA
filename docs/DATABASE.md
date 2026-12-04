# Database Design

## Overview
Implemented in `app/database/models.py` and `app/database/connection.py` using SQLAlchemy 2.0 ORM.
- **Initial Engine**: SQLite (`PRAGMA foreign_keys=ON`, `PRAGMA journal_mode=WAL`, `PRAGMA busy_timeout=5000`).
- **Future Engine**: PostgreSQL (`postgresql+psycopg://...`) via standard portable column types (`Numeric(18, 8)`, `DateTime(timezone=True)`, `JSON`).

## Authoritative Tables (16 Entities)
1. `users` — Operator accounts with `scrypt` password hashes (never plaintext).
2. `broker_accounts` — Demo-constrained (`CHECK account_type = 'DEMO'`) accounts with Fernet-encrypted tokens.
3. `broker_sessions` — Adapter connection sessions and latency tracking.
4. `market_ticks` — Normalized ticks with `source_provider` and `source_type` (`BROKER_EXECUTABLE` vs `REFERENCE_FEED`).
5. `market_candles` — M1, M5, M15 OHLC candles with completeness and gap flags.
6. `indicators` — Technical indicator snapshots linked to candles.
7. `trading_signals` — Standardized strategy signals (`CALL`, `PUT`, `NO_TRADE`) and explanations.
8. `model_predictions` — Calibrated AI probability estimates and feature snapshots.
9. `trade_proposals` — Quoted broker proposals with Expected Value and risk approval status.
10. `trades` — Executed demo contracts preserving complete decision lineage and idempotency keys.
11. `trade_results` — Authoritative settlement/reconciliation outcomes.
12. `risk_events` — Circuit breakers, cooldowns, and safety gate rejections.
13. `strategy_performance` — Rolling performance metrics by strategy, symbol, and expiry.
14. `model_versions` — Versioned ML/statistical model metadata and validation status.
15. `system_events` — Lifecycle events and audited state machine transitions.
16. `audit_logs` — Operator and system security audit records.
