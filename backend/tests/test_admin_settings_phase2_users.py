"""Phase 2 tests: Masked user list, role change & disable maker-checker, disabled login block, and audit trail."""

import json

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.core.security import create_access_token, hash_password
from app.models.enterprise import AuditLog
from app.models.tenant import Tenant
from app.models.user import User


def _auth(user_id: str, role: str, tenant_id: str) -> dict[str, str]:
    token = create_access_token(
        subject=user_id,
        tenant_id=tenant_id,
        role=role,
        email=f"{user_id}@bank.local",
    )
    return {"Authorization": f"Bearer {token}"}


async def _stepup(client: AsyncClient, hdrs: dict[str, str]) -> dict[str, str]:
    res = await client.post("/api/v1/admin/logs/step-up", headers={**hdrs, "X-MFA-Code": "654321"})
    assert res.status_code == 200
    return {**hdrs, "X-Logs-Stepup-Token": res.json()["data"]["stepup_token"]}


@pytest.mark.asyncio
async def test_settings_users_rbac_and_stepup(client: AsyncClient) -> None:
    tenant = "tenant_u_rbac"

    assert (await client.get("/api/v1/admin/settings/users")).status_code == 401
    assert (await client.get("/api/v1/admin/settings/users/changes")).status_code == 401

    for role in ("customer", "employee", "risk_officer", "hr", "marketing"):
        hdrs = _auth(f"{role}_u1", role, tenant)
        assert (await client.get("/api/v1/admin/settings/users", headers=hdrs)).status_code == 403
        assert (await client.get("/api/v1/admin/settings/users/changes", headers=hdrs)).status_code == 403
        assert (
            await client.post(
                "/api/v1/admin/settings/users/changes",
                headers=hdrs,
                json={"target_user_id": "u1", "action_type": "disable"},
            )
        ).status_code == 403
        assert (
            await client.post("/api/v1/admin/settings/users/changes/c1/approve", headers=hdrs)
        ).status_code == 403
        assert (
            await client.post("/api/v1/admin/settings/users/changes/c1/reject", headers=hdrs)
        ).status_code == 403

    admin_hdrs = _auth("admin_u1", "admin", tenant)
    assert (await client.get("/api/v1/admin/settings/users", headers=admin_hdrs)).status_code == 200
    # Step-up required before user-modifying endpoints
    assert (
        await client.post(
            "/api/v1/admin/settings/users/changes",
            headers=admin_hdrs,
            json={"target_user_id": "u1", "action_type": "disable"},
        )
    ).status_code == 403
    assert (
        await client.post("/api/v1/admin/settings/users/changes/c1/approve", headers=admin_hdrs)
    ).status_code == 403


@pytest.mark.asyncio
async def test_users_masked_list_role_change_disable_login_block_and_audit(client: AsyncClient) -> None:
    from app.core.database import get_db
    from app.main import app

    tenant = "tenant_u_mc"
    emp_email = "tariq.secret.officer@example.com"
    emp_name = "Tariq Secret FullName"
    cust_email = "layla.customer.private@example.com"
    cust_name = "Layla FullPrivateName"
    password = "StrongUserPass123!"

    async for db in app.dependency_overrides[get_db]():
        db.add(Tenant(id=tenant, name="Users Bank", slug="users-bank", business_mode="banking"))
        db.add(Tenant(id="tenant_u_other", name="Other Bank", slug="other-bank", business_mode="banking"))
        db.add(
            User(
                id="emp_u_target",
                tenant_id=tenant,
                email=emp_email,
                hashed_password=hash_password(password),
                full_name=emp_name,
                role="employee",
                is_active=True,
            )
        )
        db.add(
            User(
                id="cust_u_target",
                tenant_id=tenant,
                email=cust_email,
                hashed_password=hash_password(password),
                full_name=cust_name,
                role="customer",
                is_active=True,
            )
        )
        db.add(
            User(
                id="other_tenant_user",
                tenant_id="tenant_u_other",
                email="other.tenant.leak@bank.local",
                hashed_password=hash_password(password),
                full_name="Other Tenant Person",
                role="employee",
                is_active=True,
            )
        )
        await db.commit()
        break

    # 1. Employee logs in once -> populates last_login_at
    r_login_emp = await client.post(
        "/api/v1/auth/login",
        json={"email": emp_email, "password": password, "tenant_id": tenant},
    )
    assert r_login_emp.status_code == 200
    assert r_login_emp.json()["data"]["role"] == "employee"

    admin_maker = await _stepup(client, _auth("admin_u_maker", "admin", tenant))
    admin_checker = await _stepup(client, _auth("admin_u_checker", "admin", tenant))

    # 2. List users -> masked emails only, NO full email or full name, includes role, status, last_login_at
    r_list = await client.get("/api/v1/admin/settings/users", headers=admin_maker)
    assert r_list.status_code == 200
    raw_list_json = json.dumps(r_list.json())
    assert emp_email not in raw_list_json
    assert cust_email not in raw_list_json
    assert emp_name not in raw_list_json
    assert cust_name not in raw_list_json
    assert "other.tenant.leak@bank.local" not in raw_list_json

    items = {u["id"]: u for u in r_list.json()["data"]["items"]}
    assert set(items.keys()) == {"emp_u_target", "cust_u_target"}
    assert items["emp_u_target"]["email_masked"] == "ta***@example.com"
    assert items["emp_u_target"]["role"] == "employee"
    assert items["emp_u_target"]["status"] == "active"
    assert items["emp_u_target"]["last_login_at"] is not None
    assert items["cust_u_target"]["last_login_at"] is None

    # 3. Role change requires a second admin; self-approval is refused
    r_role_req = await client.post(
        "/api/v1/admin/settings/users/changes",
        headers=admin_maker,
        json={
            "target_user_id": "emp_u_target",
            "action_type": "role_change",
            "new_role": "risk_officer",
            "reason": "Promote to risk desk",
        },
    )
    assert r_role_req.status_code == 200
    role_chg = r_role_req.json()["data"]
    assert role_chg["status"] == "pending_approval"
    assert role_chg["old_role"] == "employee"
    assert role_chg["new_role"] == "risk_officer"
    assert emp_email not in json.dumps(role_chg)

    # Self-approval and self-rejection refused
    r_self = await client.post(
        f"/api/v1/admin/settings/users/changes/{role_chg['id']}/approve",
        headers=admin_maker,
    )
    assert r_self.status_code == 403
    assert "SELF_APPROVAL_FORBIDDEN" in r_self.json()["error"]["message"]

    # Role unchanged before second-admin approval
    r_still_emp = await client.post(
        "/api/v1/auth/login",
        json={"email": emp_email, "password": password, "tenant_id": tenant},
    )
    assert r_still_emp.json()["data"]["role"] == "employee"

    # Second admin approves -> role updates to risk_officer
    r_role_ok = await client.post(
        f"/api/v1/admin/settings/users/changes/{role_chg['id']}/approve",
        headers=admin_checker,
        json={"reason": "Confirmed by second admin"},
    )
    assert r_role_ok.status_code == 200
    assert r_role_ok.json()["data"]["status"] == "approved"
    assert r_role_ok.json()["data"]["approved_by_user_id"] == "admin_u_checker"

    r_now_risk = await client.post(
        "/api/v1/auth/login",
        json={"email": emp_email, "password": password, "tenant_id": tenant},
    )
    assert r_now_risk.status_code == 200
    assert r_now_risk.json()["data"]["role"] == "risk_officer"

    # 4. Disable action through maker-checker -> disabled user cannot log in
    r_dis_req = await client.post(
        "/api/v1/admin/settings/users/changes",
        headers=admin_maker,
        json={
            "target_user_id": "cust_u_target",
            "action_type": "disable",
            "reason": "Account compromise report",
        },
    )
    assert r_dis_req.status_code == 200
    dis_id = r_dis_req.json()["data"]["id"]

    # Still active before approval
    assert (
        await client.post(
            "/api/v1/auth/login",
            json={"email": cust_email, "password": password, "tenant_id": tenant},
        )
    ).status_code == 200

    # Approve by second admin
    r_dis_ok = await client.post(
        f"/api/v1/admin/settings/users/changes/{dis_id}/approve",
        headers=admin_checker,
    )
    assert r_dis_ok.status_code == 200
    assert r_dis_ok.json()["data"]["new_is_active"] is False

    # Disabled user cannot log in
    r_blocked_login = await client.post(
        "/api/v1/auth/login",
        json={"email": cust_email, "password": password, "tenant_id": tenant},
    )
    assert r_blocked_login.status_code == 403
    assert "disabled" in r_blocked_login.json()["error"]["message"].lower()

    # User list reflects updated role and disabled status without full email
    r_list_after = await client.get("/api/v1/admin/settings/users", headers=admin_checker)
    after_items = {u["id"]: u for u in r_list_after.json()["data"]["items"]}
    assert after_items["emp_u_target"]["role"] == "risk_officer"
    assert after_items["cust_u_target"]["status"] == "disabled"
    assert after_items["cust_u_target"]["is_active"] is False

    # 5. Verify audit logs recorded and no full email stored in user-management audit details
    async for db in app.dependency_overrides[get_db]():
        audits = (
            await db.execute(select(AuditLog).where(AuditLog.tenant_id == tenant))
        ).scalars().all()
        event_types = {a.event_type for a in audits}
        assert "ADMIN_SETTINGS_USERS_VIEW" in event_types
        assert "ADMIN_USER_CHANGE_REQUESTED" in event_types
        assert "ADMIN_USER_CHANGE_SELF_APPROVAL_DENIED" in event_types
        assert "ADMIN_USER_CHANGE_APPROVED" in event_types
        for a in audits:
            if a.event_type.startswith("ADMIN_USER") or a.event_type == "ADMIN_SETTINGS_USERS_VIEW":
                details_str = json.dumps(a.details or {})
                assert emp_email not in details_str
                assert cust_email not in details_str
        break

    r_verify = await client.get("/api/v1/audit/verify", headers=admin_checker)
    assert r_verify.status_code == 200
    assert r_verify.json()["data"]["valid"] is True
