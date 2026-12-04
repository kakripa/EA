# Testing Strategy & Verification

## Test Suites
- `tests/unit/`:
  - Phase 1: `test_config.py`, `test_database.py`, `test_state_manager.py`, `test_broker_registry.py`, `test_market_data_normalizer.py`, `test_security.py`
  - Phase 2: `test_candle_builder.py`, `test_data_quality.py`, `test_session_filter.py`, `test_market_data_collector.py`
  - Phase 3: `test_indicators.py`, `test_price_action.py`, `test_strategies.py`
  - Phase 4: `test_expected_value.py`, `test_hybrid_intelligence.py`
  - Phase 5: `test_backtesting.py`
  - Phase 6: `test_deriv_adapter.py` (protocol-level simulation fixture tests)
  - Phase 7: `test_risk_manager.py`, `test_execution_coordinator.py`, `test_api_security.py`
- `tests/integration/`: `test_market_data_persistence.py`, `test_api_control_plane.py`, `test_failure_recovery.py`, `test_demo_soak_and_recovery.py`
- `tests/safety/`: Critical fail-closed tests (`test_demo_safety_gate.py`, `test_deriv_demo_verification.py`, `test_security_invariants.py`, `test_pending_broker_placeholders.py`) verifying rejection of `REAL`, `UNKNOWN`, non-`VRTC`, unverified accounts, `IMPLEMENTATION_PENDING` brokers, and secret-redaction/API isolation invariants.
- `tests/broker_simulation/`: Test-only `SimulatedTestBrokerAdapter` (never registered as a live production broker).

## Running Tests on Windows 10
Activate `.venv` and run:
```powershell
python -m pytest -v
```
To run only safety gate tests:
```powershell
python -m pytest tests/safety -v
```
