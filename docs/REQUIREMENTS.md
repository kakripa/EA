# Authoritative Project Requirements

- **Language & Runtime**: Python 3.14 (Windows 10 initial development; Linux VPS future deployment).
- **Market Scope**: Forex currency pairs only.
- **Execution Mode**: Strict **DEMO-ONLY** automated execution in Release 1. No real-money switches or live endpoints.
- **Contract Expiries**: Configurable between 1 and 5 minutes (60–300 seconds), subject to broker availability.
- **Backend & Dashboard**: FastAPI backend (localhost default) + Streamlit dark dashboard initially, designed cleanly for future React frontend consumption.
- **Database**: SQLite initially with PostgreSQL-compatible SQLAlchemy schema.
- **Initial Broker**: Deriv official API (`https://developers.deriv.com/`).
- **Additional Brokers**: Pocket Option, Quotex, IQ Option, Olymp Trade — research and `IMPLEMENTATION_PENDING` placeholders only until official authorized APIs are verified.
