"""Statistical performance reporting for backtest results."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from decimal import Decimal, ROUND_HALF_UP

from app.intelligence.statistical_model import wilson_interval
from backtesting.models import (
    BacktestReport,
    EquityPoint,
    PerformanceBucket,
    SimulatedTradeRecord,
)


def _build_bucket(label: str, items: Sequence[SimulatedTradeRecord]) -> PerformanceBucket:
    total = len(items)
    wins = sum(1 for t in items if t.outcome == "WIN")
    losses = sum(1 for t in items if t.outcome == "LOSS")
    ties = sum(1 for t in items if t.outcome == "TIE")
    settled = wins + losses
    win_rate = (wins / settled) if settled > 0 else 0.0
    loss_rate = (losses / settled) if settled > 0 else 0.0
    net_pnl = sum((t.net_pnl for t in items), Decimal("0"))
    avg_ev = (
        (net_pnl / Decimal(total)).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)
        if total > 0
        else Decimal("0")
    )
    ci_low, ci_high = wilson_interval(wins, settled) if settled > 0 else (0.0, 1.0)

    return PerformanceBucket(
        label=label,
        trades=total,
        wins=wins,
        losses=losses,
        ties=ties,
        win_rate=round(win_rate, 6),
        loss_rate=round(loss_rate, 6),
        net_pnl=net_pnl.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP),
        avg_ev_per_trade=avg_ev,
        win_rate_ci_95=(round(ci_low, 6), round(ci_high, 6)),
    )


def build_backtest_report(
    *,
    starting_balance: Decimal,
    trades: Sequence[SimulatedTradeRecord],
    skipped_counts: dict[str, int],
) -> BacktestReport:
    """Compute full statistical, drawdown, EV, CI, and slice breakdowns."""
    ordered = sorted(trades, key=lambda t: t.expiry_time)
    balance = starting_balance
    peak_balance = starting_balance
    max_dd_amount = Decimal("0")
    max_dd_pct = 0.0
    equity_curve: list[EquityPoint] = []

    for trade in ordered:
        balance += trade.net_pnl
        if balance > peak_balance:
            peak_balance = balance
        dd_amount = peak_balance - balance
        dd_pct = float(dd_amount / peak_balance) if peak_balance > Decimal("0") else 0.0
        if dd_amount > max_dd_amount:
            max_dd_amount = dd_amount
        if dd_pct > max_dd_pct:
            max_dd_pct = dd_pct
        equity_curve.append(
            EquityPoint(
                timestamp=trade.expiry_time,
                balance=balance.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP),
                drawdown_pct=round(dd_pct, 6),
            )
        )

    total = len(ordered)
    wins = sum(1 for t in ordered if t.outcome == "WIN")
    losses = sum(1 for t in ordered if t.outcome == "LOSS")
    ties = sum(1 for t in ordered if t.outcome == "TIE")
    settled = wins + losses
    win_rate = (wins / settled) if settled > 0 else 0.0
    loss_rate = (losses / settled) if settled > 0 else 0.0
    net_return_amount = (balance - starting_balance).quantize(
        Decimal("0.000001"), rounding=ROUND_HALF_UP
    )
    net_return_pct = float(net_return_amount / starting_balance)
    ev_per_trade = (
        (net_return_amount / Decimal(total)).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)
        if total > 0
        else Decimal("0")
    )
    ci_low, ci_high = wilson_interval(wins, settled) if settled > 0 else (0.0, 1.0)

    by_expiry_groups: dict[int, list[SimulatedTradeRecord]] = defaultdict(list)
    by_inst_groups: dict[str, list[SimulatedTradeRecord]] = defaultdict(list)
    by_strat_groups: dict[str, list[SimulatedTradeRecord]] = defaultdict(list)

    for trade in ordered:
        by_expiry_groups[trade.expiry_seconds].append(trade)
        by_inst_groups[trade.instrument].append(trade)
        for strat_id in trade.strategy_ids:
            by_strat_groups[strat_id].append(trade)

    return BacktestReport(
        total_trades=total,
        wins=wins,
        losses=losses,
        ties=ties,
        win_rate=round(win_rate, 6),
        loss_rate=round(loss_rate, 6),
        starting_balance=starting_balance,
        ending_balance=balance.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP),
        net_return_amount=net_return_amount,
        net_return_pct=round(net_return_pct, 6),
        expected_value_per_trade=ev_per_trade,
        max_drawdown_amount=max_dd_amount.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP),
        max_drawdown_pct=round(max_dd_pct, 6),
        win_rate_ci_95=(round(ci_low, 6), round(ci_high, 6)),
        by_expiry={
            exp: _build_bucket(f"{exp}s", items)
            for exp, items in sorted(by_expiry_groups.items())
        },
        by_instrument={
            inst: _build_bucket(inst, items)
            for inst, items in sorted(by_inst_groups.items())
        },
        by_strategy={
            strat: _build_bucket(strat, items)
            for strat, items in sorted(by_strat_groups.items())
        },
        skipped_counts=dict(sorted(skipped_counts.items())),
        equity_curve=tuple(equity_curve),
        trades=tuple(ordered),
    )


def format_report_summary(report: BacktestReport) -> str:
    """Format a human-readable backtest summary report."""
    lines = [
        "=== Backtest Summary ===",
        f"Total Trades : {report.total_trades} (W={report.wins}, L={report.losses}, T={report.ties})",
        f"Win Rate     : {report.win_rate:.2%} (95% CI: [{report.win_rate_ci_95[0]:.2%}, {report.win_rate_ci_95[1]:.2%}])",
        f"Net Return   : {report.net_return_amount} ({report.net_return_pct:.2%})",
        f"Realized EV  : {report.expected_value_per_trade} / trade",
        f"Max Drawdown : {report.max_drawdown_amount} ({report.max_drawdown_pct:.2%})",
    ]
    if report.by_expiry:
        lines.append("By Expiry    : " + ", ".join(f"{k}s={v.trades}t/{v.win_rate:.1%}" for k, v in report.by_expiry.items()))
    return "\n".join(lines)
