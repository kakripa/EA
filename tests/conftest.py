"""Shared Pytest fixtures for Universal Binary Options EA test suites."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path
import sys

import pytest

# Ensure workspace root is importable
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.config import Settings  # noqa: E402
from app.database.connection import DatabaseManager  # noqa: E402


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    """Create isolated test settings with temporary SQLite database and logs."""
    return Settings(
        app_env="testing",
        demo_mode=True,
        allow_live_trading=False,
        database_url=f"sqlite:///{(tmp_path / 'test_ea.db').as_posix()}",
        log_dir=tmp_path / "logs",
    )


@pytest.fixture
def db_manager(test_settings: Settings) -> Generator[DatabaseManager, None, None]:
    """Initialize a fresh SQLite schema per test and dispose cleanly."""
    manager = DatabaseManager(test_settings.database_url)
    manager.initialize_schema()
    try:
        yield manager
    finally:
        manager.dispose()
