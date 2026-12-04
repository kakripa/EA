# Security Architecture

## Implemented Safeguards (Phase 1)
- **Secret Isolation**: Credentials and keys live in local `.env` (gitignored) and are wrapped in Pydantic `SecretStr`.
- **Encryption at Rest**: Broker tokens are encrypted via `cryptography.fernet.Fernet` (`CredentialCipher` in `app/core/security.py`).
- **Password Hashing**: Salted `hashlib.scrypt` with constant-time `hmac.compare_digest` verification.
- **Log Redaction**: `SecretRedactionFilter` and `JsonLogFormatter` in `app/monitoring/logging.py` mask tokens, secrets, and passwords in both console and rotating log files.
- **Localhost Default**: `API_HOST` defaults to `127.0.0.1` in development mode.
- **Database Integrity**: Parameterized SQLAlchemy ORM queries and SQLite foreign-key/check constraints.

## Implemented Safeguards (Phase 7 — FastAPI & Dashboard Security)
- **Signed Operator Tokens**: HMAC-SHA256 signed Bearer tokens (`SignedTokenService`) with expiration and revocation (`/auth/logout`), backed by `scrypt` hashed operator accounts (`UserRepository`) and single-use `/auth/bootstrap`.
- **Rate Limiting & CSRF Origin Protection**: `SlidingWindowRateLimiter` on auth and control mutations plus `is_allowed_localhost_origin` blocking cross-origin state changes.
- **Zero Live-Trading Surface**: No live-money endpoint or switch exists in the FastAPI router or Streamlit UI; `/api/v1/brokers/deriv/connect` encrypts tokens at rest and fails closed on non-`VRTC` accounts.

## Implemented Safeguards (Phase 8 — Security Verification & Readiness)
- **Automated Security Invariant Tests (`tests/safety/test_security_invariants.py`)**: Verifies JSON/console secret redaction, absence of live-trading routes, thin dashboard isolation from broker/crypto modules, and strict `wss://` TLS checks.
- **Readiness CLI (`scripts/verify_readiness.py`)**: Validates demo lock, prohibited recovery flags, localhost binding, encryption/session key strength, and SQLite/PostgreSQL connectivity before testing.
