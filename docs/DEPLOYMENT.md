# Deployment Guide — Universal Binary Options EA (DEMO-ONLY)

> **STRICT DEMO-ONLY MANDATE:** Release 1 operates exclusively in `DEMO_MODE="true"`. Never connect real-money broker tokens or deploy unauthenticated trading endpoints to the public internet.

---

## 1. Windows 10 Local Deployment (Initial Setup)

### Step 1: Install Python 3.14 (64-bit)
1. Download Python 3.14.x (Windows 64-bit) from [https://www.python.org/downloads/windows/](https://www.python.org/downloads/windows/).
2. Run the installer and check:
   - **Add python.exe to PATH**
   - **Install launcher (py.exe)**
3. Verify in PowerShell or Command Prompt (`cmd`):
   ```powershell
   py -3.14 --version
   ```
   - Expected output: `Python 3.14.x`

### Step 2: Create & Activate Virtual Environment (`.venv`)
Open PowerShell or Command Prompt inside the extracted project root folder:
```powershell
py -3.14 -m venv .venv
```
Activate the environment:
- **Command Prompt (`cmd.exe`):**
  ```bat
  .venv\Scripts\activate.bat
  ```
- **PowerShell:**
  ```powershell
  .\.venv\Scripts\Activate.ps1
  ```
  *(If PowerShell blocks scripts, use `cmd.exe` or run `Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned` once.)*

### Step 3: Install Dependencies
```powershell
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

### Step 4: Configure `.env` & Generate Encryption Keys
1. Copy `.env.example` to `.env`:
   - PowerShell: `Copy-Item .env.example .env`
   - CMD: `copy .env.example .env`
2. Generate local Fernet and session keys:
   ```powershell
   python scripts/generate_key.py
   ```
3. Paste the generated `APP_ENCRYPTION_KEY=...` and `SESSION_SECRET_KEY=...` values into `.env`.
4. Confirm `DEMO_MODE="true"`, `APP_ENV="development"`, and `API_HOST="127.0.0.1"` remain unchanged.
5. *(Optional for Deriv Demo)* Register your Native App ID at [https://developers.deriv.com/](https://developers.deriv.com/) and generate a `trade`-scoped Personal Access Token (`pat_...`) at [https://home.deriv.com/dashboard/profile/api-tokens](https://home.deriv.com/dashboard/profile/api-tokens), then set `DERIV_APP_ID` / `DERIV_DEMO_TOKEN` in `.env` (or connect securely later via the dashboard).

### Step 5: Initialize SQLite & Verify Readiness
```powershell
python scripts/init_db.py
python scripts/verify_readiness.py
```
Expected readiness output: `"ready_for_demo_testing": true`.

### Step 6: Run the Full Verification Suite
```powershell
python -m pytest -v
```
Run critical safety tests specifically:
```powershell
python -m pytest tests/safety -v
```

### Step 7: Launch Backend API & Dark Streamlit Dashboard
Open **two** terminals with `.venv` activated:
1. **Terminal 1 — FastAPI Control API (`127.0.0.1:8000`):**
   ```powershell
   python -m app.api.server
   ```
2. **Terminal 2 — Dark Streamlit Dashboard (`127.0.0.1:8501`):**
   ```powershell
   python -m streamlit run app/dashboard/app.py
   ```
3. Open `http://127.0.0.1:8501` in your browser, complete **First-Run Operator Setup**, sign in, and connect your **Deriv Demo Account** in **Broker Management** (monitoring stays stopped until you explicitly enable demo testing).

---

## 2. Linux VPS Deployment (Ubuntu 22.04 / 24.04 — Demo Mode)

### Step 1: System Prerequisites & Non-Root User
```bash
sudo apt update && sudo apt install -y python3.14 python3.14-venv postgresql postgresql-contrib nginx ufw
sudo useradd --create-home --shell /bin/bash ea_operator
```

### Step 2: Configure PostgreSQL Database
```bash
sudo -u postgres psql -c "CREATE USER ea_user WITH PASSWORD 'CHANGE_THIS_STRONG_PASSWORD';"
sudo -u postgres psql -c "CREATE DATABASE universal_ea OWNER ea_user;"
```
Update `.env` (owned by `ea_operator` with `chmod 600 .env`):
```ini
APP_ENV="staging"
DEMO_MODE="true"
API_HOST="127.0.0.1"
API_PORT="8000"
DASHBOARD_HOST="127.0.0.1"
DASHBOARD_PORT="8501"
DATABASE_URL="postgresql+psycopg://ea_user:CHANGE_THIS_STRONG_PASSWORD@127.0.0.1:5432/universal_ea"
```
Then inside the project root as `ea_operator`:
```bash
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python scripts/generate_key.py   # paste keys into .env
python scripts/init_db.py
python scripts/verify_readiness.py
```

### Step 3: Supervise with `systemd`
Create `/etc/systemd/system/universal-ea-api.service`:
```ini
[Unit]
Description=Universal Binary Options EA - FastAPI Control Plane (DEMO)
After=network.target postgresql.service

[Service]
User=ea_operator
WorkingDirectory=/opt/universal-binary-options-ea
EnvironmentFile=/opt/universal-binary-options-ea/.env
ExecStart=/opt/universal-binary-options-ea/.venv/bin/python -m app.api.server
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
```
Create `/etc/systemd/system/universal-ea-dashboard.service`:
```ini
[Unit]
Description=Universal Binary Options EA - Dark Streamlit Dashboard (DEMO)
After=universal-ea-api.service

[Service]
User=ea_operator
WorkingDirectory=/opt/universal-binary-options-ea
EnvironmentFile=/opt/universal-binary-options-ea/.env
ExecStart=/opt/universal-binary-options-ea/.venv/bin/python -m streamlit run app/dashboard/app.py --server.address 127.0.0.1 --server.port 8501 --server.headless true
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
```
Enable & start services:
```bash
sudo systemctl daemon-reload
sudo systemctl enable --now universal-ea-api universal-ea-dashboard
```

### Step 4: Firewall & Remote Access Security
- **Recommended:** Keep ports `8000` and `8501` closed to the public internet and access the dashboard solely over an SSH tunnel:
  ```bash
  ssh -L 8501:127.0.0.1:8501 ea_operator@YOUR_VPS_IP
  ```
- Enable `ufw` firewall allowing only SSH (and HTTPS `443` only if fronted by an authenticated TLS reverse proxy):
  ```bash
  sudo ufw default deny incoming
  sudo ufw default allow outgoing
  sudo ufw allow OpenSSH
  sudo ufw enable
  ```
- Monitor logs in `logs/universal_ea.log` (automatically rotated at 5 MB with secret redaction).
