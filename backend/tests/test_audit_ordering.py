from datetime import UTC, datetime
from unittest.mock import patch

import pytest
from httpx import AsyncClient

from app.core.security import create_access_token
from app.services.enterprise.admin import EnterpriseAdminService


@pytest.mark.asyncio
async def test_audit_chain_verifies_when_rows_share_identical_timestamp(client: AsyncClient) -> None:
    from app.core.database import get_db
    from app.main import app

    tenant = "tenant_audit_tie_01"
    fixed_dt = datetime(2026, 11, 29, 12, 0, 0, tzinfo=UTC)
    descending_uuids = [
        "ffffffff-0000-0000-0000-000000000001",
        "88888888-0000-0000-0000-000000000002",
        "11111111-0000-0000-0000-000000000003",
    ]
    uuid_iter = iter(descending_uuids)

    class _FixedDatetime:
        @staticmethod
        def now(_tz=None):
            return fixed_dt

    async for db in app.dependency_overrides[get_db]():
        with (
            patch("app.services.enterprise.admin.datetime", _FixedDatetime),
            patch("app.services.enterprise.admin.uuid.uuid4", side_effect=lambda: next(uuid_iter)),
        ):
            for idx in range(3):
                entry = await EnterpriseAdminService.record_audit_event(
                    tenant_id=tenant,
                    actor_id=f"actor_{idx}",
                    actor_email=f"actor_{idx}@bank.local",
                    actor_role="admin",
                    event_type="AUDIT_TIE_TEST",
                    target_resource=f"res:{idx}",
                    status="SUCCESS",
                    db=db,
                )
                entry.created_at = fixed_dt
            await db.commit()
        break

    token = create_access_token("admin_tie", tenant, "admin", "admin@bank.local")
    res = await client.get(
        "/api/v1/audit/verify",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    body = res.json()["data"]
    assert body["valid"] is True, f"Audit chain failed on identical timestamps: {body}"
    assert body["checked_count"] == 3
