"""Unit tests for SQLite schema initialization, constraints, and repositories."""

from __future__ import annotations

from sqlalchemy import func, inspect, select
from sqlalchemy.exc import IntegrityError

import pytest

from app.core.exceptions import DatabaseError
from app.database.connection import DatabaseManager
from app.database.models import AuditLog, BrokerAccount, SystemEvent
from app.database.repositories import SystemRepository

EXPECTED_TABLES = {
    "users",
    "broker_accounts",
    "broker_sessions",
    "market_ticks",
    "market_candles",
    "indicators",
    "trading_signals",
    "model_predictions",
    "trade_proposals",
    "trades",
    "trade_results",
    "risk_events",
    "strategy_performance",
    "model_versions",
    "system_events",
    "audit_logs",
}


@pytest.mark.unit
def test_all_16_tables_are_created(db_manager: DatabaseManager) -> None:
    inspector = inspect(db_manager.engine)
    tables = set(inspector.get_table_names())
    assert EXPECTED_TABLES.issubset(tables)
    assert db_manager.health_check() is True


@pytest.mark.unit
def test_system_repository_persists_events_and_audit_logs(db_manager: DatabaseManager) -> None:
    with db_manager.session_scope() as session:
        repo = SystemRepository(session)
        repo.record_system_event(
            event_type="TEST_EVENT",
            component="test_database",
            message="Verified transaction commit",
        )
        repo.record_audit_log(
            actor="pytest",
            action="VERIFY_SCHEMA",
            resource="sqlite",
            outcome="SUCCESS",
        )

    with db_manager.session_scope() as session:
        system_events_count = session.scalar(select(func.count()).select_from(SystemEvent))
        audit_logs_count = session.scalar(select(func.count()).select_from(AuditLog))
        assert system_events_count == 1
        assert audit_logs_count == 1


@pytest.mark.unit
def test_broker_account_demo_check_constraint_rejects_live_row(
    db_manager: DatabaseManager,
) -> None:
    with pytest.raises((DatabaseError, IntegrityError)):
        with db_manager.session_scope() as session:
            session.add(
                BrokerAccount(
                    broker_name="deriv",
                    account_reference="CR999999",
                    account_type="REAL",
                    is_demo_verified=False,
                    encrypted_token="encrypted_placeholder",
                )
            )
