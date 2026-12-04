"""Unit tests for Pydantic Settings validation and safety invariants."""

from __future__ import annotations

from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.config import Settings


@pytest.mark.unit
def test_default_settings_enforce_demo_and_risk_defaults() -> None:
    settings = Settings(_env_file=None)
    assert settings.demo_mode is True
    assert settings.allow_live_trading is False
    assert settings.api_host == "127.0.0.1"
    assert settings.default_stake_pct == Decimal("0.01")
    assert settings.max_stake_pct == Decimal("0.01")
    assert settings.max_daily_loss_pct == Decimal("0.03")
    assert settings.max_consecutive_losses == 3
    assert settings.max_trades_per_hour == 6
    assert settings.max_simultaneous_contracts == 1
    assert settings.min_payout_pct == Decimal("0.75")
    assert settings.martingale_enabled is False
    assert settings.grid_trading_enabled is False
    assert settings.stake_doubling_enabled is False
    assert settings.auto_restart_after_daily_loss is False


@pytest.mark.unit
def test_disabling_demo_mode_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, demo_mode=False)


@pytest.mark.unit
def test_enabling_live_trading_or_martingale_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, allow_live_trading=True)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, martingale_enabled=True)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, grid_trading_enabled=True)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, stake_doubling_enabled=True)


@pytest.mark.unit
def test_hybrid_ai_weights_must_sum_to_one() -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            weight_technical=Decimal("0.50"),
            weight_price_action=Decimal("0.50"),
            weight_statistical=Decimal("0.25"),
            weight_ml=Decimal("0.20"),
        )


@pytest.mark.unit
def test_deriv_endpoint_settings_enforce_tls_and_forbid_real_ws() -> None:
    settings = Settings(_env_file=None)
    assert settings.deriv_api_base_url == "https://api.derivws.com"
    assert settings.deriv_ws_url == "wss://api.derivws.com/trading/v1/options/ws/demo"

    with pytest.raises(ValidationError):
        Settings(_env_file=None, deriv_api_base_url="http://api.derivws.com")
    with pytest.raises(ValidationError):
        Settings(_env_file=None, deriv_ws_url="wss://api.derivws.com/trading/v1/options/ws/real")

