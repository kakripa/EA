"""Unit tests for payout-adjusted Expected Value engine."""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.intelligence.expected_value import (
    ExpectedValueEngine,
    calculate_break_even_probability,
    calculate_expected_value,
)


@pytest.mark.unit
def test_break_even_probability_and_ev_formula() -> None:
    # For payout r = 0.80, break-even p = 1 / 1.80 = 0.555556
    be = calculate_break_even_probability(Decimal("0.80"))
    assert be == Decimal("0.555556")

    ev_at_be = calculate_expected_value(
        stake=Decimal("10.00"),
        payout_rate=Decimal("0.80"),
        win_probability=be,
    )
    assert abs(ev_at_be) <= Decimal("0.0001")

    # Positive EV at p = 0.62, r = 0.80, S = 10 -> 10 * (0.62 * 0.80 - 0.38) = 1.16
    ev_pos = calculate_expected_value(
        stake=Decimal("10.00"),
        payout_rate=Decimal("0.80"),
        win_probability=Decimal("0.62"),
    )
    assert ev_pos == Decimal("1.160000")


@pytest.mark.unit
def test_ev_engine_enforces_min_payout_and_uncertainty_discount() -> None:
    engine = ExpectedValueEngine(
        min_payout_rate=Decimal("0.75"),
        uncertainty_discount=Decimal("0.02"),
        min_ev_roi=Decimal("0.01"),
    )

    # Rejects payout < 75% even with high win probability
    low_payout = engine.evaluate(
        stake=Decimal("10.00"),
        payout_rate=Decimal("0.70"),
        estimated_probability=Decimal("0.68"),
    )
    assert low_payout.is_positive_ev is False

    # Rejects marginal probability that turns <= break-even after 2% uncertainty margin
    marginal = engine.evaluate(
        stake=Decimal("10.00"),
        payout_rate=Decimal("0.80"),
        estimated_probability=Decimal("0.57"),
    )
    assert marginal.is_positive_ev is False

    # Approves genuinely positive EV after uncertainty margin
    approved = engine.evaluate(
        stake=Decimal("10.00"),
        payout_rate=Decimal("0.82"),
        estimated_probability=Decimal("0.64"),
    )
    assert approved.is_positive_ev is True
    assert approved.expected_value > Decimal("0")
