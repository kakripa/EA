"""Unit tests for ForexSessionFilter market hours, overlaps, and rollover windows."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.market_data.session_filter import ForexSession, ForexSessionFilter


@pytest.mark.unit
def test_session_filter_identifies_london_ny_overlap_and_weekend_closure() -> None:
    session_filter = ForexSessionFilter()

    # Wednesday 14:30 UTC -> London + New York overlap
    overlap_status = session_filter.evaluate(
        datetime(2026, 1, 7, 14, 30, 0, tzinfo=timezone.utc)
    )
    assert overlap_status.is_market_open is True
    assert overlap_status.is_tradable is True
    assert overlap_status.primary_session == ForexSession.LONDON_NY_OVERLAP

    # Saturday 12:00 UTC -> Weekend closed
    weekend_status = session_filter.evaluate(
        datetime(2026, 1, 10, 12, 0, 0, tzinfo=timezone.utc)
    )
    assert weekend_status.is_market_open is False
    assert weekend_status.is_tradable is False
    assert weekend_status.primary_session == ForexSession.WEEKEND_CLOSED

    # Tuesday 22:05 UTC -> Daily rollover illiquid window
    rollover_status = session_filter.evaluate(
        datetime(2026, 1, 6, 22, 5, 0, tzinfo=timezone.utc)
    )
    assert rollover_status.is_market_open is True
    assert rollover_status.is_rollover_window is True
    assert rollover_status.is_tradable is False
    assert rollover_status.primary_session == ForexSession.ROLLOVER_ILLIQUID
