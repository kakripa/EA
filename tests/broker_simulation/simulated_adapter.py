"""Simulated broker adapter strictly for unit/safety testing.

This module is NOT a real broker integration and MUST remain confined to
``tests/broker_simulation/``. Real broker adapters are implemented in
``app/brokers/`` starting in Phase 6.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from app.brokers.base_adapter import (
    AccountInfo,
    AccountMode,
    AdapterStatus,
    BaseBrokerAdapter,
    ContractOption,
    Quote,
    SymbolInfo,
    TradeDirection,
    TradeExecutionResult,
    TradeRequest,
    TradeStatusResult,
)
from app.core.exceptions import DemoVerificationError


class SimulatedTestBrokerAdapter(BaseBrokerAdapter):
    """In-memory test simulation adapter implementing BaseBrokerAdapter."""

    def __init__(
        self,
        *,
        broker_name: str = "simulated_demo_broker",
        adapter_status: AdapterStatus = AdapterStatus.READY,
        account_mode: AccountMode = AccountMode.DEMO,
        is_demo_verified: bool = True,
        account_reference: str = "VRTC-TEST-001",
    ) -> None:
        self.broker_name = broker_name
        self.adapter_status = adapter_status
        self._account_mode = account_mode
        self._is_demo_verified = is_demo_verified
        self._account_reference = account_reference
        self._connected = False
        self._authenticated = False

    async def connect(self) -> None:
        self._connected = True

    async def authenticate(self) -> bool:
        self._authenticated = True
        return True

    async def verify_demo_account(self) -> AccountInfo:
        if self._account_mode != AccountMode.DEMO or not self._is_demo_verified:
            raise DemoVerificationError(
                f"Simulated verification failed for mode={self._account_mode.value}"
            )
        return await self.get_account_information()

    async def get_account_information(self) -> AccountInfo:
        return AccountInfo(
            broker_name=self.broker_name,
            account_reference=self._account_reference,
            account_mode=self._account_mode,
            is_demo_verified=self._is_demo_verified,
            currency="USD",
            balance=Decimal("10000.00"),
            verified_at=datetime.now(timezone.utc),
        )

    async def get_market_data(self, symbol: str, count: int = 100) -> list[dict[str, Any]]:
        return [{"symbol": symbol, "mid": "1.08500", "count": count}]

    async def get_available_symbols(self) -> list[SymbolInfo]:
        return [
            SymbolInfo(
                symbol="EURUSD",
                display_name="EUR/USD",
                market="forex",
                is_open=True,
                min_stake=Decimal("1.00"),
                max_stake=Decimal("1000.00"),
                pip_size=Decimal("0.0001"),
            )
        ]

    async def get_contract_options(self, symbol: str) -> list[ContractOption]:
        return [
            ContractOption(
                symbol=symbol,
                contract_type=TradeDirection.CALL,
                duration_seconds=60,
                min_duration_seconds=60,
                max_duration_seconds=300,
                payout_rate=Decimal("0.82"),
            )
        ]

    async def get_quote(
        self,
        *,
        symbol: str,
        direction: TradeDirection,
        stake: Decimal,
        expiry_seconds: int,
        currency: str,
    ) -> Quote:
        now = datetime.now(timezone.utc)
        return Quote(
            proposal_id="SIM-PROP-1",
            broker_name=self.broker_name,
            symbol=symbol,
            direction=direction,
            stake=stake,
            currency=currency,
            expiry_seconds=expiry_seconds,
            payout_rate=Decimal("0.82"),
            ask_price=stake,
            spot_price=Decimal("1.08500"),
            quoted_at=now,
            expires_at=now + timedelta(seconds=30),
        )

    async def execute_demo_trade(self, request: TradeRequest) -> TradeExecutionResult:
        return TradeExecutionResult(
            accepted=True,
            broker_name=self.broker_name,
            broker_contract_id="SIM-CONTRACT-1",
            idempotency_key=request.idempotency_key,
            entry_price=Decimal("1.08500"),
            executed_at=datetime.now(timezone.utc),
            status="OPEN",
        )

    async def get_trade_status(self, broker_contract_id: str) -> TradeStatusResult:
        return TradeStatusResult(
            broker_contract_id=broker_contract_id,
            status="SETTLED",
            is_settled=True,
            outcome="WIN",
            entry_price=Decimal("1.08500"),
            exit_price=Decimal("1.08540"),
            gross_payout=Decimal("18.20"),
            net_profit_loss=Decimal("8.20"),
            reconciled_at=datetime.now(timezone.utc),
        )

    async def reconcile_trade(self, broker_contract_id: str) -> TradeStatusResult:
        return await self.get_trade_status(broker_contract_id)

    async def disconnect(self) -> None:
        self._connected = False
        self._authenticated = False
