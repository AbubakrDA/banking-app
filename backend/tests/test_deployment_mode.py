import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.core.security import create_access_token
from app.models.enterprise import AuditLog
from app.models.tenant import OrganizationSettings, Tenant
from app.services.integrations import (
    CloudDeployNotConfiguredError,
    CloudDeployProvider,
    StubCloudDeployProvider,
)


def _auth(user_id: str, role: str, tenant_id: str) -> dict[str, str]:
    token = create_access_token(
        subject=user_id,
        tenant_id=tenant_id,
        role=role,
        email=f"{user_id}@bank.local",
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_deployment_mode_default_valid_invalid_rbac_and_audit(client: AsyncClient) -> None:
    from app.core.database import get_db
    from app.main import app

    tenant = "tenant_deploy_01"
    async for db in app.dependency_overrides[get_db]():
        db.add(Tenant(id=tenant, name="Sudan Demo Bank", slug="sudan-demo-bank", business_mode="banking"))
        await db.commit()
        break

    admin_hdrs = _auth("admin_d1", "admin", tenant)

    # 1. Default value is 'native'
    r_get = await client.get("/api/v1/tenants/settings", headers=admin_hdrs)
    assert r_get.status_code == 200
    assert r_get.json()["data"]["deployment_mode"] == "native"
    assert r_get.json()["data"]["cloud_notice"] is None

    # 2. Non-admin roles rejected with 403
    for role in ("customer", "employee", "risk_officer", "hr", "marketing"):
        r_denied = await client.patch(
            "/api/v1/tenants/settings",
            headers=_auth(f"{role}_d1", role, tenant),
            json={"deployment_mode": "docker"},
        )
        assert r_denied.status_code == 403

    # 3. Invalid value rejected with 422
    r_bad = await client.patch(
        "/api/v1/tenants/settings",
        headers=admin_hdrs,
        json={"deployment_mode": "kubernetes_magic"},
    )
    assert r_bad.status_code == 422

    # 4. Each valid value accepted ('docker', 'native', 'cloud') and audited
    for mode in ("docker", "native", "cloud"):
        r_ok = await client.patch(
            "/api/v1/tenants/settings",
            headers=admin_hdrs,
            json={"deployment_mode": mode},
        )
        assert r_ok.status_code == 200
        assert r_ok.json()["data"]["deployment_mode"] == mode
        if mode == "cloud":
            assert r_ok.json()["data"]["cloud_notice"] == "Cloud deployment is not configured yet."

    # 5. Audit log recorded and hash chain verifies
    async for db in app.dependency_overrides[get_db]():
        logs = (
            await db.execute(
                select(AuditLog).where(
                    AuditLog.tenant_id == tenant,
                    AuditLog.event_type == "ORG_DEPLOYMENT_MODE_UPDATED",
                )
            )
        ).scalars().all()
        assert len(logs) == 3
        org = (
            await db.execute(select(OrganizationSettings).where(OrganizationSettings.tenant_id == tenant))
        ).scalar_one()
        assert org.deployment_mode == "cloud"
        break

    r_verify = await client.get("/api/v1/audit/verify", headers=admin_hdrs)
    assert r_verify.status_code == 200
    assert r_verify.json()["data"]["valid"] is True


@pytest.mark.asyncio
async def test_cloud_deploy_stub_raises_not_configured() -> None:
    provider = StubCloudDeployProvider()
    assert isinstance(provider, CloudDeployProvider)
    with pytest.raises(CloudDeployNotConfiguredError, match="not configured"):
        await provider.deploy(tenant_id="tenant_deploy_01")
