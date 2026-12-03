"""Phase 1 tests: Admin settings console skeleton, RBAC, step-up, maker-checker, deployment_mode reuse, and audit logging."""

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.core.security import create_access_token
from app.models.admin_settings import SETTINGS_SECTIONS, AdminSetting, AdminSettingChange
from app.models.enterprise import AuditLog
from app.models.tenant import OrganizationSettings, Tenant


def _auth(user_id: str, role: str, tenant_id: str) -> dict[str, str]:
    token = create_access_token(
        subject=user_id,
        tenant_id=tenant_id,
        role=role,
        email=f"{user_id}@bank.local",
    )
    return {"Authorization": f"Bearer {token}"}


async def _get_stepup_headers(client: AsyncClient, auth_headers: dict[str, str]) -> dict[str, str]:
    res = await client.post("/api/v1/admin/logs/step-up", headers={**auth_headers, "X-MFA-Code": "654321"})
    assert res.status_code == 200
    token = res.json()["data"]["stepup_token"]
    return {**auth_headers, "X-Logs-Stepup-Token": token}


@pytest.mark.asyncio
async def test_settings_endpoints_reject_all_non_admin_roles_and_require_stepup(client: AsyncClient) -> None:
    tenant = "tenant_settings_rbac"

    assert (await client.get("/api/v1/admin/settings")).status_code == 401
    assert (await client.get("/api/v1/admin/settings/changes")).status_code == 401

    for role in ("customer", "employee", "risk_officer", "hr", "marketing"):
        hdrs = _auth(f"{role}_s1", role, tenant)
        assert (await client.get("/api/v1/admin/settings", headers=hdrs)).status_code == 403
        assert (await client.get("/api/v1/admin/settings/changes", headers=hdrs)).status_code == 403
        assert (
            await client.post(
                "/api/v1/admin/settings/changes",
                headers=hdrs,
                json={"section": "logs", "setting_key": "log_retention_days", "new_value": 120},
            )
        ).status_code == 403
        assert (
            await client.post("/api/v1/admin/settings/changes/chg-1/approve", headers=hdrs)
        ).status_code == 403
        assert (
            await client.post("/api/v1/admin/settings/changes/chg-1/reject", headers=hdrs)
        ).status_code == 403

    admin_hdrs = _auth("admin_s1", "admin", tenant)
    overview = await client.get("/api/v1/admin/settings", headers=admin_hdrs)
    assert overview.status_code == 200
    assert overview.json()["data"]["sections"] == list(SETTINGS_SECTIONS)

    # Admin without step-up is refused on data-modifying settings actions
    no_stepup = await client.post(
        "/api/v1/admin/settings/changes",
        headers=admin_hdrs,
        json={"section": "logs", "setting_key": "log_retention_days", "new_value": 120},
    )
    assert no_stepup.status_code == 403
    assert (
        await client.post("/api/v1/admin/settings/changes/chg-1/approve", headers=admin_hdrs)
    ).status_code == 403
    assert (
        await client.post("/api/v1/admin/settings/changes/chg-1/reject", headers=admin_hdrs)
    ).status_code == 403


@pytest.mark.asyncio
async def test_settings_maker_checker_deployment_mode_self_approval_refused_and_audited(
    client: AsyncClient,
) -> None:
    from app.core.database import get_db
    from app.main import app

    tenant = "tenant_settings_mc"
    async for db in app.dependency_overrides[get_db]():
        db.add(Tenant(id=tenant, name="Settings Bank", slug="settings-bank", business_mode="banking"))
        db.add(
            OrganizationSettings(
                id="org_settings_mc",
                tenant_id=tenant,
                company_name="Settings Bank",
                deployment_mode="native",
            )
        )
        await db.commit()
        break

    admin_maker = await _get_stepup_headers(client, _auth("admin_maker", "admin", tenant))
    admin_checker = await _get_stepup_headers(client, _auth("admin_checker", "admin", tenant))

    # 1. View overview (audited) and confirm deployment_mode reuses OrganizationSettings ("native")
    r_overview = await client.get("/api/v1/admin/settings", headers=admin_maker)
    assert r_overview.status_code == 200
    data = r_overview.json()["data"]
    assert data["deployment_mode"] == "native"
    assert data["cloud_notice"] is None

    # 2. Propose deployment_mode -> cloud via maker-checker
    r_req = await client.post(
        "/api/v1/admin/settings/changes",
        headers=admin_maker,
        json={
            "section": "deployment",
            "setting_key": "deployment_mode",
            "new_value": "cloud",
            "reason": "Switch organization stub to cloud target",
        },
    )
    assert r_req.status_code == 200
    req_data = r_req.json()["data"]
    change_id = req_data["id"]
    assert req_data["old_value"] == "native"
    assert req_data["new_value"] == "cloud"
    assert req_data["status"] == "pending_approval"
    assert req_data["requested_by_user_id"] == "admin_maker"
    assert req_data["approved_by_user_id"] is None

    # Before approval, live OrganizationSettings must still be native
    r_before = await client.get("/api/v1/tenants/settings", headers=admin_maker)
    assert r_before.status_code == 200
    assert r_before.json()["data"]["deployment_mode"] == "native"

    # 3. Self-approval AND self-rejection refused with 403
    r_self_approve = await client.post(
        f"/api/v1/admin/settings/changes/{change_id}/approve",
        headers=admin_maker,
        json={"reason": "Self approve attempt"},
    )
    assert r_self_approve.status_code == 403
    assert "SELF_APPROVAL_FORBIDDEN" in r_self_approve.json()["error"]["message"]

    r_self_reject = await client.post(
        f"/api/v1/admin/settings/changes/{change_id}/reject",
        headers=admin_maker,
    )
    assert r_self_reject.status_code == 403

    # 4. Second admin approves -> OrganizationSettings updated & cloud notice returned
    r_approve = await client.post(
        f"/api/v1/admin/settings/changes/{change_id}/approve",
        headers=admin_checker,
        json={"reason": "Verified cloud stub readiness"},
    )
    assert r_approve.status_code == 200
    app_data = r_approve.json()["data"]
    assert app_data["status"] == "approved"
    assert app_data["requested_by_user_id"] == "admin_maker"
    assert app_data["approved_by_user_id"] == "admin_checker"
    assert app_data["decided_at"] is not None

    r_after = await client.get("/api/v1/admin/settings", headers=admin_checker)
    assert r_after.status_code == 200
    assert r_after.json()["data"]["deployment_mode"] == "cloud"
    assert r_after.json()["data"]["cloud_notice"] == "Cloud deployment is not configured yet."

    # Also verify existing /api/v1/tenants/settings reflects the approved value
    r_org = await client.get("/api/v1/tenants/settings", headers=admin_checker)
    assert r_org.status_code == 200
    assert r_org.json()["data"]["deployment_mode"] == "cloud"

    # 5. Propose numeric setting change in users section and reject, then propose another and approve
    r_rej_req = await client.post(
        "/api/v1/admin/settings/changes",
        headers=admin_maker,
        json={"section": "logs", "setting_key": "log_retention_days", "new_value": 180},
    )
    assert r_rej_req.status_code == 200
    rej_id = r_rej_req.json()["data"]["id"]

    r_rej = await client.post(
        f"/api/v1/admin/settings/changes/{rej_id}/reject",
        headers=admin_checker,
        json={"reason": "Keep 90 days default"},
    )
    assert r_rej.status_code == 200
    assert r_rej.json()["data"]["status"] == "rejected"

    r_users_req = await client.post(
        "/api/v1/admin/settings/changes",
        headers=admin_maker,
        json={"section": "users", "setting_key": "staff_idle_timeout_minutes", "new_value": 15},
    )
    assert r_users_req.status_code == 200
    users_chg_id = r_users_req.json()["data"]["id"]
    assert (
        await client.post(f"/api/v1/admin/settings/changes/{users_chg_id}/approve", headers=admin_checker)
    ).status_code == 200

    # Cross-tenant isolation check
    other_admin = await _get_stepup_headers(client, _auth("other_adm", "admin", "tenant_other_iso"))
    assert (await client.get("/api/v1/admin/settings/changes", headers=other_admin)).json()["data"]["items"] == []
    assert (
        await client.post(f"/api/v1/admin/settings/changes/{users_chg_id}/approve", headers=other_admin)
    ).status_code == 404

    # 6. Verify DB state and audit log trail (views, requests, denials, approvals, rejections)
    async for db in app.dependency_overrides[get_db]():
        setting_row = (
            await db.execute(
                select(AdminSetting).where(
                    AdminSetting.tenant_id == tenant,
                    AdminSetting.section == "users",
                    AdminSetting.setting_key == "staff_idle_timeout_minutes",
                )
            )
        ).scalar_one()
        assert setting_row.value_json["value"] == 15
        assert setting_row.updated_by_user_id == "admin_maker"
        assert setting_row.approved_by_user_id == "admin_checker"

        chg_row = (
            await db.execute(select(AdminSettingChange).where(AdminSettingChange.id == change_id))
        ).scalar_one()
        assert chg_row.old_value_json["value"] == "native"
        assert chg_row.new_value_json["value"] == "cloud"

        audit_events = (
            await db.execute(select(AuditLog.event_type).where(AuditLog.tenant_id == tenant))
        ).scalars().all()
        assert "ADMIN_SETTINGS_VIEW" in audit_events
        assert "ADMIN_SETTINGS_CHANGE_REQUESTED" in audit_events
        assert "ADMIN_SETTINGS_SELF_APPROVAL_DENIED" in audit_events
        assert "ADMIN_SETTINGS_CHANGE_APPROVED" in audit_events
        assert "ADMIN_SETTINGS_CHANGE_REJECTED" in audit_events
        break

    verify_res = await client.get("/api/v1/audit/verify", headers=admin_checker)
    assert verify_res.status_code == 200
    assert verify_res.json()["data"]["valid"] is True
