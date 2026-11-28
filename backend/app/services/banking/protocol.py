from datetime import datetime
from typing import Protocol

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.banking import BankAccount, BankCard, BankTransaction
from app.models.customer import Customer


class BankingAPI(Protocol):
    """Protocol abstracting core banking system operations (never connects to a real bank)."""

    async def seed_dev_data(self, db: AsyncSession, tenant_id: str) -> None: ...

    async def list_accounts(
        self, db: AsyncSession, tenant_id: str, customer_id: str | None = None
    ) -> list[BankAccount]: ...

    async def get_account(
        self, db: AsyncSession, tenant_id: str, account_id: str
    ) -> BankAccount | None: ...

    async def list_transactions(
        self,
        db: AsyncSession,
        tenant_id: str,
        account_id: str | None = None,
        customer_id: str | None = None,
        min_amount_minor: int | None = None,
        max_amount_minor: int | None = None,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[BankTransaction], int]: ...

    async def list_cards(
        self, db: AsyncSession, tenant_id: str, customer_id: str | None = None
    ) -> list[BankCard]: ...

    async def search_customers(
        self, db: AsyncSession, tenant_id: str, query: str | None = None
    ) -> list[Customer]: ...
