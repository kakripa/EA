"""Integration tests for FastAPI ControlPlane endpoints (requires fastapi & sqlalchemy)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.api.server import create_app
from app.api.service import ControlPlaneService
from app.config import Settings
from app.core.security import generate_encryption_key, generate_session_secret
from app.lifecycle import ApplicationLifecycle


@pytest.mark.integration
def test_api_bootstrap_login_controls_and_demo_verification(tmp_path) -> None:
    db_file = tmp_path / "api_test.db"
    settings = Settings(
        app_env="testing",
        database_url=f"sqlite:///{db_file.as_posix()}",
        log_dir=tmp_path / "logs",
        app_encryption_key=generate_encryption_key(),
        session_secret_key=generate_session_secret(32),
    )
    lifecycle = ApplicationLifecycle(settings=settings)
    service = ControlPlaneService(lifecycle=lifecycle)
    app = create_app(service)

    with TestClient(app) as client:
        # Unauthenticated status denied
        unauth = client.get("/api/v1/status")
        assert unauth.status_code == 401

        health = client.get("/health")
        assert health.status_code == 200
        assert health.json()["demo_mode"] is True
        assert health.json()["allow_live_trading"] is False

        # Bootstrap initial operator
        boot = client.post(
            "/auth/bootstrap",
            json={"username": "admin", "password": "StrongDemoPassword123!"},
        )
        assert boot.status_code == 200
        assert boot.json()["created"] is True

        # Second bootstrap forbidden
        boot2 = client.post(
            "/auth/bootstrap",
            json={"username": "attacker", "password": "StrongDemoPassword123!"},
        )
        assert boot2.status_code == 400

        login = client.post(
            "/auth/login",
            json={"username": "admin", "password": "StrongDemoPassword123!"},
        )
        assert login.status_code == 200
        token = login.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        # Cannot enable DEMO trading before verified DEMO broker account exists
        blocked = client.post("/api/v1/controls/enable-demo-trading", headers=headers)
        assert blocked.status_code == 400

        # Monitoring and Emergency Stop transitions work cleanly
        mon = client.post("/api/v1/controls/start-monitoring", headers=headers)
        assert mon.status_code == 200
        assert mon.json()["state"] == "MONITORING"

        estop = client.post(
            "/api/v1/controls/emergency-stop",
            json={"reason": "Test emergency halt"},
            headers=headers,
        )
        assert estop.status_code == 200
        assert estop.json()["state"] == "STOPPED"
