"""Development-only database seeder creating one user per banking role and sample accounts."""

import asyncio
import os
import sys
import uuid
from pathlib import Path

_BACKEND_DIR = str(Path(__file__).resolve().parents[1])
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

from sqlalchemy import select

from app.core.config import settings
from app.core.database import async_session_maker
from app.core.security import hash_password
from app.models.tenant import OrganizationSettings, Tenant
from app.models.user import User
from app.services.banking.mock_bank import MockBankingAPI

DEV_USERS = [
    ("cust_user_01", "customer@conversabank.example.com", "Layla Al-Mansoor", "customer"),
    ("emp_user_01", "employee@conversabank.example.com", "Tariq Branch Officer", "employee"),
    ("risk_user_01", "risk@conversabank.example.com", "Nadia Risk Officer", "risk_officer"),
    ("admin_user_01", "admin@conversabank.example.com", "Alex Chen", "admin"),
    ("hr_user_01", "hr@conversabank.example.com", "Salma HR Lead", "hr"),
    ("mkt_user_01", "marketing@conversabank.example.com", "Kareem Marketing", "marketing"),
]


async def seed() -> None:
    app_env = (os.environ.get("APP_ENV") or os.environ.get("ENVIRONMENT") or settings.ENVIRONMENT).strip().lower()
    if app_env != "development":
        print(f"REFUSED: seed_dev.py only runs when APP_ENV=development (got '{app_env}').", file=sys.stderr)
        raise SystemExit(1)

    password = os.environ.get("DEV_SEED_PASSWORD") or "DevBankPass123!"
    tenant_id = settings.DEFAULT_TENANT_ID

    async with async_session_maker() as db:
        await MockBankingAPI().seed_dev_data(db, tenant_id)

        t_res = await db.execute(select(Tenant).where(Tenant.id == tenant_id))
        if not t_res.scalar_one_or_none():
            db.add(Tenant(id=tenant_id, name="Sudan Demo Bank", slug=tenant_id, business_mode="banking"))
            await db.flush()

        org_res = await db.execute(select(OrganizationSettings).where(OrganizationSettings.tenant_id == tenant_id))
        if not org_res.scalar_one_or_none():
            db.add(
                OrganizationSettings(
                    id=str(uuid.uuid4()),
                    tenant_id=tenant_id,
                    company_name="Sudan Demo Bank",
                    deployment_mode="native",
                )
            )

        for uid, email, full_name, role in DEV_USERS:
            existing = await db.execute(select(User).where(User.email == email, User.tenant_id == tenant_id))
            if not existing.scalar_one_or_none():
                db.add(
                    User(
                        id=uid,
                        tenant_id=tenant_id,
                        email=email,
                        hashed_password=hash_password(password),
                        full_name=full_name,
                        role=role,
                        is_active=True,
                    )
                )

        await db.commit()
        print(f"Seeded {len(DEV_USERS)} dev users and banking data for tenant '{tenant_id}'.")


if __name__ == "__main__":
    asyncio.run(seed())
