"""Generate local encryption and session secrets for `.env` configuration."""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.core.security import generate_encryption_key, generate_session_secret  # noqa: E402


def main() -> int:
    """Print newly generated Fernet and session secrets (never logged or saved automatically)."""
    fernet_key = generate_encryption_key()
    session_secret = generate_session_secret()
    print("Copy these values into your local `.env` file (do NOT commit `.env`):")
    print(f'APP_ENCRYPTION_KEY="{fernet_key}"')
    print(f'SESSION_SECRET_KEY="{session_secret}"')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
