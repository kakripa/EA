"""Initialize the Universal Binary Options EA SQLite database schema."""

from __future__ import annotations

import sys
from pathlib import Path

# Allow direct execution via `python scripts/init_db.py`
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.config import get_settings  # noqa: E402
from app.database.connection import DatabaseManager  # noqa: E402
from app.monitoring.logging import configure_logging  # noqa: E402


def main() -> int:
    """Create all database tables and verify connectivity."""
    settings = get_settings()
    logger = configure_logging(log_level=settings.log_level, log_dir=settings.log_dir)

    db = DatabaseManager(settings.database_url)
    try:
        db.initialize_schema()
        if not db.health_check():
            logger.error("Database health check failed after initialization.")
            return 1
        logger.info("Database schema initialized successfully (%s).", settings.database_url)
        print(f"OK: Database initialized at {settings.database_url}")
        return 0
    finally:
        db.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
