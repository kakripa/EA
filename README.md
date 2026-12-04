# Universal Binary Options EA

A modular, security-first Python 3.14 automated binary options **DEMO-ONLY** trading platform designed around a decoupled universal trading intelligence engine, strict multi-layer risk and demo-safety gates, and an extensible broker adapter architecture.

> **STRICT DEMO-ONLY MANDATE:** Release 1 operates exclusively in `DEMO_MODE`. Live-money trading endpoints, switches, and real-account execution paths are intentionally absent and actively blocked at multiple independent layers.

---

## Current Development Status

| Phase | Scope | Status |
|---|---|---|
| **Phase 1** | Project foundation, config validation, logging, 16-table SQLite schema, `StateManager`, `BrokerRegistry`, `DemoSafetyGate`, initial tests & docs | **Completed (Foundation)** |
| **Phase 2** | Market data collector, M1/M5/M15 candle builder, gap/staleness checks | **Completed** |
| **Phase 3** | Technical indicators, price action, 8 strategies & signal aggregator | **Completed** |
| **Phase 4** | Hybrid AI intelligence, probability calibration & EV engine | **Completed** |
| **Phase 5** | Walk-forward backtesting engine (60s–300s expiries) | **Completed** |
| **Phase 6** | Deriv official REST PAT + single-use OTP DEMO WebSocket integration (`account_type=demo` verification, `active_symbols`, `contracts_for`, `proposal`, `buy`, `proposal_open_contract`) | **Completed** |
| **Phase 7** | Full Risk Manager, Execution Coordinator, FastAPI backend & Streamlit dark dashboard | **Completed** |
| **Phase 8** | Extended demo soak testing, fault recovery & security verification | **Completed** |
| **Phase 9** | Additional broker research & `IMPLEMENTATION_PENDING` adapter placeholders | **Completed** |

*(All 9 phases of Universal Binary Options EA Release 1 are complete and strictly locked to `DEMO_MODE=True`.)*

---

## System Requirements (Windows 10 Initial Development)

- **Operating System:** Windows 10 (64-bit) — future deployment target: Linux VPS.
- **Python:** **Python 3.14.x** (64-bit) from [python.org](https://www.python.org/downloads/windows/).
  - During installation, check **"Add python.exe to PATH"** and **"Install launcher (py.exe)"**.
- **Privileges:** Standard user permissions (no administrator rights required).

---

## Step-by-Step Windows 10 Installation

Open **either** PowerShell **or** Command Prompt (`cmd.exe`) in the project root folder.

### 1. Verify Python 3.14 is Installed

- **PowerShell:**
  ```powershell
  py -3.14 --version
  ```
- **Command Prompt (`cmd`):**
  ```bat
  py -3.14 --version
  ```
- **Expected output:** `Python 3.14.x`
- **Common error:** `'py' is not recognized` → Re-run the Python 3.14 installer and enable **"Install launcher"** and **"Add Python to PATH"**, then open a new terminal window.

### 2. Create a Python Virtual Environment (`.venv`)

- **PowerShell or Command Prompt:**
  ```powershell
  py -3.14 -m venv .venv
  ```
- **What it does:** Creates an isolated Python environment inside `.venv/` so project packages do not conflict with system Python.

### 3. Activate the Virtual Environment

- **Command Prompt (`cmd`) — Recommended if PowerShell blocks scripts:**
  ```bat
  .venv\Scripts\activate.bat
  ```
- **PowerShell:**
  ```powershell
  .\.venv\Scripts\Activate.ps1
  ```
- **Expected output:** Your terminal prompt now starts with `(.venv)`.
- **Common PowerShell error:** `cannot be loaded because running scripts is disabled on this system.`
  - **Fix 1 (no policy change needed):** Use Command Prompt (`cmd`) and run `.venv\Scripts\activate.bat`, **or** run Python directly via `.venv\Scripts\python.exe ...`.
  - **Fix 2 (allow local scripts for your Windows user only):**
    ```powershell
    Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
    ```

### 4. Upgrade `pip` and Install Dependencies

Always use `python -m pip` inside the activated `.venv`:

```powershell
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

- **Expected output:** Packages install cleanly without compilation errors and end with `Successfully installed ...`.

---

## Configuration (`.env`)

1. Copy `.env.example` to `.env`:
   - **PowerShell:**
     ```powershell
     Copy-Item .env.example .env
     ```
   - **Command Prompt (`cmd`):**
     ```bat
     copy .env.example .env
     ```
2. Generate local encryption and session keys:
   ```powershell
   python scripts/generate_key.py
   ```
   Copy the printed `APP_ENCRYPTION_KEY` and `SESSION_SECRET_KEY` lines into your `.env` file.
3. Confirm `DEMO_MODE="true"` and `API_HOST="127.0.0.1"` remain unchanged in `.env`.

---

## Initializing the SQLite Database & Running the Foundation Check

1. **Initialize the SQLite database (creates `data/universal_ea.db` with all 16 tables):**
   ```powershell
   python scripts/init_db.py
   ```
   - **Expected output:** `OK: Database initialized at sqlite:///./data/universal_ea.db`

2. **Run the Phase 1 lifecycle health check:**
   ```powershell
   python -m app.main
   ```
   - To keep the lifecycle loop running until `Ctrl+C`:
     ```powershell
     python -m app.main --daemon
     ```

---

## Running Tests

Run the full Pytest suite (unit tests + critical demo safety gate tests):

```powershell
python -m pytest -v
```

Run only the demo-safety gate tests:

```powershell
python -m pytest tests/safety -v
```

- **Expected output:** All Phase 1 tests pass (`passed in ...s`).

---

## Running the FastAPI Backend & Dark Streamlit Dashboard (Windows 10)

Open **two** terminal windows in your project root, with `.venv` activated in each:

1. **Terminal 1 — Start the FastAPI Control API (`127.0.0.1:8000`):**
   ```powershell
   python -m app.api.server
   ```
   - **Expected output:** `Uvicorn running on http://127.0.0.1:8000`

2. **Terminal 2 — Start the Dark Streamlit Dashboard (`127.0.0.1:8501`):**
   ```powershell
   python -m streamlit run app/dashboard/app.py
   ```
   - Open your browser at `http://127.0.0.1:8501`.
   - On first run, complete the **First-Run Operator Setup** form to create your local operator account.
   - To connect a **Deriv Demo Account**, open **Broker Management**, obtain your Native App ID from [https://developers.deriv.com/](https://developers.deriv.com/) and a `trade`-scoped PAT (`pat_...`) from [https://home.deriv.com/dashboard/profile/api-tokens](https://home.deriv.com/dashboard/profile/api-tokens), and enter them into the demo verification form. Real-money accounts (`account_type=real`, `CR*`, `MF*`, `MLT*`) and `/ws/real` endpoints are strictly rejected.

---

## Troubleshooting

- **`ModuleNotFoundError: No module named 'app'`**: Run commands from the project root directory and use `python -m pytest` or `python -m app.main` instead of bare script paths.
- **`ConfigurationError: DEMO_MODE must be True`**: Ensure `.env` has `DEMO_MODE="true"`. Release 1 forbids disabling demo mode.
- **`sqlite3.OperationalError: unable to open database file`**: Run `python scripts/init_db.py` from the project root so the `data/` directory is created automatically.

---

## Documentation Index

Detailed engineering documentation lives in [`docs/`](docs/):
- [`ARCHITECTURE.md`](docs/ARCHITECTURE.md)
- [`REQUIREMENTS.md`](docs/REQUIREMENTS.md)
- [`DATABASE.md`](docs/DATABASE.md)
- [`BROKER_INTEGRATION.md`](docs/BROKER_INTEGRATION.md)
- [`TRADING_STRATEGIES.md`](docs/TRADING_STRATEGIES.md)
- [`AI_MODELS.md`](docs/AI_MODELS.md)
- [`RISK_MANAGEMENT.md`](docs/RISK_MANAGEMENT.md)
- [`SECURITY.md`](docs/SECURITY.md)
- [`TESTING.md`](docs/TESTING.md)
- [`DEPLOYMENT.md`](docs/DEPLOYMENT.md)
- [`CHANGELOG.md`](docs/CHANGELOG.md)
