"""Unit tests for operational state machine transitions and audit hooks."""

from __future__ import annotations

import pytest

from app.core.exceptions import StateTransitionError
from app.core.state_manager import OperationalState, StateManager


@pytest.mark.unit
def test_valid_state_transition_flow() -> None:
    recorded = []
    manager = StateManager(on_transition=recorded.append)
    assert manager.current_state == OperationalState.STOPPED
    assert manager.is_execution_allowed is False

    manager.transition_sync(
        OperationalState.MONITORING,
        reason="Operator started market monitoring",
        actor="operator",
    )
    assert manager.current_state == OperationalState.MONITORING
    assert manager.is_execution_allowed is False

    manager.transition_sync(
        OperationalState.DEMO_ACTIVE,
        reason="Operator enabled demo automation",
        actor="operator",
    )
    assert manager.current_state == OperationalState.DEMO_ACTIVE
    assert manager.is_execution_allowed is True
    assert len(recorded) == 2


@pytest.mark.unit
def test_invalid_direct_transition_stopped_to_demo_active_is_blocked() -> None:
    manager = StateManager()
    with pytest.raises(StateTransitionError):
        manager.transition_sync(
            OperationalState.DEMO_ACTIVE,
            reason="Attempted unsafe direct jump",
        )
    assert manager.current_state == OperationalState.STOPPED


@pytest.mark.unit
def test_risk_halted_cannot_jump_directly_to_demo_active() -> None:
    manager = StateManager(initial_state=OperationalState.RISK_HALTED)
    with pytest.raises(StateTransitionError):
        manager.transition_sync(
            OperationalState.DEMO_ACTIVE,
            reason="Attempted bypass after risk halt",
        )
