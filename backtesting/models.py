"""Data models and configuration for binary options historical backtesting."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Final

SUPPORTED_EXPIRIES: Final[tuple[int, ...]] = (60, 120, 180, 240, 300)


@dataclass(frozen=True, slots=True)
class BacktestConfig:
    """Configuration governing historical replay, execution latency, and contract rules."""

    initial_balance: Decimal = Decimal("10000.00")
    stake_pct: Decimal = Decimal("0.01")
    default_payout_rate: Decimal = Decimal("0.82")
    min_payout_rate: Decimal = Decimal("0.75")
    execution_latency_seconds: int = 1
    slippage_price: Decimal = Decimal("0.00000")
    max_simultaneous_contracts: int = 1
    skip_low_quality_candles: bool = True
    enforce_session_filter: bool = False
    unavailable_expiries: frozenset[int] = frozenset()
    unavailable_instruments: frozenset[str] = frozenset()
    payout_by_expiry: dict[int, Decimal] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.initial_balance <= Decimal("0"):
            raise ValueError("initial_balance must be positive.")
        if not (Decimal("0") < self.stake_pct <= Decimal("0.05")):
            raise ValueError("stake_pct must be in (0, 0.05].")
        if self.execution_latency_seconds < 0:
            raise ValueError("execution_latency_seconds cannot be negative.")
        if self.max_simultaneous_contracts < 1:
            raise ValueError("max_simultaneous_contracts must be >= 1.")


@dataclass(frozen=True, slots=True)
class SimulatedTradeRecord:
    """Immutable record of a single backtested binary contract."""

    instrument: str
    source_provider: str
    direction: str
    strategy_ids: tuple[str, ...]
    signal_time: datetime
    entry_time: datetime
    expiry_time: datetime
    expiry_seconds: int
    entry_price: Decimal
    exit_price: Decimal
    stake: Decimal
    payout_rate: Decimal
    outcome: str  # "WIN", "LOSS", "TIE"
    net_pnl: Decimal
    estimated_probability: float
    quoted_ev: Decimal


@dataclass(frozen=True, slots=True)
class PerformanceBucket:
    """Aggregated backtest statistics for a slice (expiry, instrument, or strategy)."""

    label: str
    trades: int
    wins: int
    losses: int
    ties: int
    win_rate: float
    loss_rate: float
    net_pnl: Decimal
    avg_ev_per_trade: Decimal
    win_rate_ci_95: tuple[float, float]


@dataclass(frozen=True, slots=True)
class EquityPoint:
    """Single point on the backtest equity curve."""

    timestamp: datetime
    balance: Decimal
    drawdown_pct: float


@dataclass(frozen=True, slots=True)
class BacktestReport:
    """Comprehensive statistical backtest performance report."""

    total_trades: int
    wins: int
    losses: int
    ties: int
    win_rate: float
    loss_rate: float
    starting_balance: Decimal
    ending_balance: Decimal
    net_return_amount: Decimal
    net_return_pct: float
    expected_value_per_trade: Decimal
    max_drawdown_amount: Decimal
    max_drawdown_pct: float
    win_rate_ci_95: tuple[float, float]
    by_expiry: dict[int, PerformanceBucket]
    by_instrument: dict[str, PerformanceBucket]
    by_strategy: dict[str, PerformanceBucket]
    skipped_counts: dict[str, int]
    equity_curve: tuple[EquityPoint, ...]
    trades: tuple[SimulatedTradeRecord, ...]
