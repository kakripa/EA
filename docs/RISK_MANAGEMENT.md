# Risk Management & Demo Safety Architecture

## Initial Demo Configuration (`app/config.py`)
- **Default Stake**: `1%` of demo balance (`0.01`)
- **Maximum Stake**: `1%` of demo balance (`0.01`)
- **Maximum Daily Loss**: `3%` (`0.03`, no automatic restart)
- **Maximum Consecutive Losses**: `3` (triggers 30-minute cooldown)
- **Maximum Trades Per Hour**: `6`
- **Maximum Simultaneous Contracts**: `1`
- **Minimum Payout**: `75%` (`0.75`)
- **Prohibited Systems**: Martingale, grid recovery, stake doubling, and loss chasing are permanently disabled.

## DemoSafetyGate (Implemented in Phase 1 — `app/risk/safety_gate.py`)
Fail-closed multi-layer verification requiring:
1. `DEMO_MODE=True` and `allow_live_trading=False`.
2. Adapter status `READY`.
3. TLS broker endpoint (`wss://` or `https://`).
4. Independently verified `AccountMode.DEMO` with `is_demo_verified=True`.
5. `OperationalState.DEMO_ACTIVE`, matching account reference, positive stake, and 60–300s expiry.

## Runtime Risk & Execution Controls (Phase 7 — `app/risk/` & `app/execution/`)
- **`StakeCalculator`**: Computes bounded flat fractional stakes (`1%` cap) and raises `SafetyGateViolation` if any loss multiplier != `1` or Martingale flag is supplied.
- **`DailyLimitTracker`**: Halts trading at `3%` daily drawdown without automatic restart even across UTC day rollover until explicit operator review.
- **`CircuitBreaker`**: Enforces 3 consecutive losses -> 30-minute cooldown, max 6 trades/hour, max 1 simultaneous open contract, and `75%` minimum quoted payout.
- **`ExecutionCoordinator` & `TradeReconciler`**: Enforces idempotency keys, routes uncertain network/buy states to `RECONCILIATION_REQUIRED`, and blocks further orders until reconciled.
