# Broker Integration Architecture

## Universal Adapter Contract (`app/brokers/base_adapter.py`)
All broker adapters implement `BaseBrokerAdapter` with 12 core operations:
`connect`, `authenticate`, `verify_demo_account`, `get_account_information`, `get_market_data`, `get_available_symbols`, `get_contract_options`, `get_quote`, `execute_demo_trade`, `get_trade_status`, `reconcile_trade`, and `disconnect`.

`BrokerRegistry` (`app/brokers/registry.py`) manages adapters and raises `BrokerNotImplementedError` for any adapter marked `IMPLEMENTATION_PENDING`.

---

## Deriv Demo Adapter (Phase 6 — `READY`)
Package: `app/brokers/deriv/`

- **Official REST & DEMO WebSocket Endpoints:**
  - REST Base URL: `https://api.derivws.com` (validated by `validate_deriv_rest_base_url` in `transport.py`).
  - Account Discovery: `GET /trading/v1/options/accounts` with `Authorization: Bearer <PAT>` and `Deriv-App-ID: <app_id>`.
  - Single-Use OTP Generation: `POST /trading/v1/options/accounts/{accountId}/otp` (fresh OTP requested for every connection and reconnection; never logged).
  - Authenticated DEMO WebSocket: `wss://api.derivws.com/trading/v1/options/ws/demo?otp=...` (`validate_deriv_demo_ws_url` strictly rejects `/ws/real` and non-TLS endpoints).
- **Fail-Closed PAT & Official Demo Verification (`authentication.py`):**
  - Enforces PAT credential format (`pat_` prefix) and verifies `trade` permission without requiring `account_manage` or `payments`.
  - Verifies demo status using the official `account_type == "demo"` field returned by Deriv (does not depend exclusively on legacy `VRTC` prefixes).
  - Explicitly rejects `account_type == "real"` and real/wallet prefixes (`CR*`, `MF*`, `MLT*`, `MX*`, `CRW*`, `VRW*`) with `DemoVerificationError`.
  - Supports Fernet-decrypted tokens (`CredentialCipher`) and redacts PATs, `Authorization` headers, OTPs, and authenticated WebSocket query parameters from logs and exceptions.
- **Market Discovery & Contract Discovery (`market_data.py`):**
  - `active_symbols` filters strictly to `market == "forex"` (e.g., `frxEURUSD`) and parses `underlying_symbol`, `underlying_symbol_name`, integer/decimal `pip_size`, and `is_trading_suspended`.
  - `contracts_for` inspects `min_contract_duration` / `max_contract_duration` dynamically (e.g., `15s`, `1m`, `5m`) and intersects with supported 1–5 minute binary durations (`60`, `120`, `180`, `240`, `300` seconds).
  - `ticks_history` passes explicit bounded `count` (1–1000) and returns UTC-timestamped price ticks tagged `PriceSourceType.BROKER_EXECUTABLE` and `source_provider="deriv"`.
- **Quotes, Idempotent Execution & Reconciliation (`execution.py`):**
  - `get_quote` (`proposal` using `underlying_symbol`) calculates net payout rate `(payout - ask_price) / ask_price`.
  - `execute_demo_trade` (`buy`) tracks `idempotency_key` to prevent duplicate re-submission, verifies `account_type == "demo"` matching before submitting, parses `entry_spot`, and marks transport drops/timeouts as `RECONCILIATION_REQUIRED` instead of assuming trade acceptance.
  - `get_trade_status` and `reconcile_trade` query `proposal_open_contract` (`entry_spot`/`exit_spot`, `is_open`/`is_expired`, acquiring a fresh OTP before reconnecting if the socket dropped).

---

## Additional Brokers Research Findings (Phase 9 — `IMPLEMENTATION_PENDING`)

| Broker | Official Public Retail API? | Findings & Compliance Rationale | Code Module | Status |
|---|---|---|---|---|
| **Pocket Option** | **No** | No official REST/WebSocket developer portal or API keys exist for retail automation. Community tools rely on reverse-engineered Socket.IO frames and extracted browser `SSID` sessions, violating Terms of Service and posing credential/ban risks. | `app/brokers/pocket_option/adapter.py` | `IMPLEMENTATION_PENDING` |
| **Quotex** | **No** | No official public API, developer keys, or SDK exist. Unofficial automation reverses private browser WebSockets or uses fragile DOM clickers, creating account suspension and execution risks. | `app/brokers/quotex/adapter.py` | `IMPLEMENTATION_PENDING` |
| **IQ Option** | **No** | No official public developer API or sanctioned SDK is published for retail algorithmic trading. Unofficial wrappers mimic internal WebSocket/session traffic and fail when frontend auth/CAPTCHA changes. | `app/brokers/iq_option/adapter.py` | `IMPLEMENTATION_PENDING` |
| **Olymp Trade** | **No** | No official public REST or WebSocket API is available for retail bot trading; internal WebSockets are proprietary, undocumented, and actively protected against automated clients. | `app/brokers/olymp_trade/adapter.py` | `IMPLEMENTATION_PENDING` |

All four adapters inherit `PendingBrokerAdapter` (`AdapterStatus.IMPLEMENTATION_PENDING`) and fail closed (`BrokerNotImplementedError` / `SafetyGateViolation`). Unofficial endpoints, cookie extraction, and session scraping are strictly prohibited in this codebase.
