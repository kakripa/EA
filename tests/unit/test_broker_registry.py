"""Unit tests for BrokerRegistry and BaseBrokerAdapter contract."""

from __future__ import annotations

import pytest

from app.brokers.base_adapter import AdapterStatus
from app.brokers.registry import BrokerRegistry
from app.core.exceptions import BrokerError, BrokerNotImplementedError
from tests.broker_simulation.simulated_adapter import SimulatedTestBrokerAdapter


@pytest.mark.unit
def test_registry_registers_and_resolves_ready_adapter() -> None:
    registry = BrokerRegistry()
    adapter = SimulatedTestBrokerAdapter(broker_name="sim_deriv", adapter_status=AdapterStatus.READY)
    registry.register(adapter, description="Test simulation adapter")

    resolved = registry.get("SIM_DERIV")
    assert resolved is adapter
    assert len(registry.list_brokers()) == 1


@pytest.mark.unit
def test_registry_blocks_pending_adapter_when_require_ready_true() -> None:
    registry = BrokerRegistry()
    pending = SimulatedTestBrokerAdapter(
        broker_name="pocket_option",
        adapter_status=AdapterStatus.IMPLEMENTATION_PENDING,
    )
    registry.register(pending, description="Pending broker placeholder")

    with pytest.raises(BrokerNotImplementedError):
        registry.get("pocket_option", require_ready=True)

    assert registry.get("pocket_option", require_ready=False) is pending


@pytest.mark.unit
def test_registry_rejects_duplicate_registration_without_overwrite() -> None:
    registry = BrokerRegistry()
    adapter = SimulatedTestBrokerAdapter(broker_name="deriv")
    registry.register(adapter)
    with pytest.raises(BrokerError):
        registry.register(adapter)
