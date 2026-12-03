import json
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.core.security import create_access_token
from app.models.banking import BankAccount, BankTransfer, RiskAlert
from app.models.customer import Customer
from app.models.enterprise import AuditLog
from app.models.tool import ToolExecution
from app.services.banking.service import BankingService


def _auth(user_id: str, role: str, tenant_id: str) -> dict[str, str]:
    token = create_access_token(
        subject=user_id,
        tenant_id=tenant_id,
        role=role,
        email=f"{user_id}@bank.local",
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_admin_logs_tracking_rbac_403_for_unauthorized_roles(client: AsyncClient) -> None:
    tenant = "tenant_logs_rbac"
    endpoints = (
        "/api/v1/admin/logs",
        "/api/v1/admin/transfers/tracking",
        "/api/v1/admin/agent-activity",
        "/api/v1/admin/limit-changes",
    )

    for role in ("customer", "employee", "agent", "hr", "marketing"):
        headers = _auth(f"{role}_01", role, tenant)
        for ep in endpoints:
            res = await client.get(ep, headers=headers)
            assert res.status_code == 403, f"Expected 403 for role={role} on {ep}, got {res.status_code}"

    # Risk officer sees transfer tracking ONLY; logs, agent activity, limit changes, and /audit are 403
    risk_headers = _auth("risk_01", "risk_officer", tenant)
    assert (await client.get("/api/v1/admin/logs", headers=risk_headers)).status_code == 403
    assert (await client.get("/api/v1/admin/transfers/tracking", headers=risk_headers)).status_code == 200
    assert (await client.get("/api/v1/admin/agent-activity", headers=risk_headers)).status_code == 403
    assert (await client.get("/api/v1/admin/limit-changes", headers=risk_headers)).status_code == 403
    assert (await client.get("/api/v1/audit", headers=risk_headers)).status_code == 403

    # Admin gets 403 on logs/agent/limit-changes without step-up, and 200 after MFA step-up
    admin_headers = _auth("admin_01", "admin", tenant)
    assert (await client.get("/api/v1/admin/logs", headers=admin_headers)).status_code == 403
    stepup = await client.post("/api/v1/admin/logs/step-up", headers={**admin_headers, "X-MFA-Code": "123456"})
    assert stepup.status_code == 200
    stepup_headers = {**admin_headers, "X-Logs-Stepup-Token": stepup.json()["data"]["stepup_token"]}
    for ep in endpoints:
        res = await client.get(ep, headers=stepup_headers)
        assert res.status_code == 200, f"Expected 200 for admin on {ep}, got {res.status_code}"

    # Cross-tenant filter is refused
    cross_res = await client.get("/api/v1/admin/logs?tenant=other_tenant", headers=stepup_headers)
    assert cross_res.status_code == 403


@pytest.mark.asyncio
async def test_admin_logs_tracking_no_unmasked_pii_in_any_response(client: AsyncClient) -> None:
    from app.core.database import get_db
    from app.main import app

    tenant = "tenant_logs_pii"
    raw_acct = "100000104299"
    raw_nid_ssn = "123-45-6789"
    raw_nid_labeled = "SUD99887766"
    raw_card = "4532-0151-1283-0366"
    raw_card_compact = "4532015112830366"
    raw_name = "Layla Al-Mansoor"

    async for db in app.dependency_overrides[get_db]():
        await BankingService.bank_api.seed_dev_data(db, tenant)
        cust = Customer(
            id="cust_pii_01",
            tenant_id=tenant,
            external_id="ext_pii_01",
            name=raw_name,
            email="layla.private@example.com",
            phone="+249912345678",
            tier="premier",
            profile_metadata={"national_id_masked": "***-**-6789"},
        )
        db.add(cust)
        await db.flush()

        src_acct = BankAccount(
            id="acct_pii_src",
            tenant_id=tenant,
            customer_id=cust.id,
            account_number_masked="****1042",
            account_number_hash="hash_pii_src",
            account_type="checking",
            currency="USD",
            balance_minor=500_000,
            status="active",
        )
        dst_acct = BankAccount(
            id="acct_pii_dst",
            tenant_id=tenant,
            customer_id=cust.id,
            account_number_masked="****2088",
            account_number_hash="hash_pii_dst",
            account_type="savings",
            currency="USD",
            balance_minor=100_000,
            status="active",
        )
        db.add_all([src_acct, dst_acct])

        xfer = BankTransfer(
            id="xfer_pii_01",
            tenant_id=tenant,
            from_account_id=src_acct.id,
            to_account_id=dst_acct.id,
            customer_id=cust.id,
            requested_by_user_id="cust_user_01",
            amount_minor=25_000,
            currency="USD",
            reference=f"Payment from {raw_name} acct {raw_acct} card {raw_card}",
            status="checks_failed",
            risk_score=85,
            rejection_reason=f"Blocked NID {raw_nid_ssn} National ID: {raw_nid_labeled}",
        )
        db.add(xfer)
        db.add(
            RiskAlert(
                id="alert_pii_01",
                tenant_id=tenant,
                customer_id=cust.id,
                account_id=src_acct.id,
                transfer_id=xfer.id,
                severity="high",
                risk_score=85,
                summary=f"Card {raw_card} / NID {raw_nid_ssn} flagged",
                status="open",
            )
        )
        db.add(
            ToolExecution(
                id="tool_pii_01",
                tenant_id=tenant,
                tool_name="get_balances",
                caller_agent="accounts_agent",
                caller_id="cust_user_01",
                requested_by_user_id="cust_user_01",
                requested_by_role="customer",
                risk_level="LOW",
                status="success",
                input_parameters={
                    "account_number": raw_acct,
                    "national_id": raw_nid_ssn,
                    "card_number": raw_card,
                },
                raw_result={"full_name": raw_name, "account_number": raw_acct},
                error_message=f"Check failed for {raw_name} card {raw_card} NID {raw_nid_ssn}",
                duration_ms=12.5,
            )
        )
        db.add(
            AuditLog(
                tenant_id=tenant,
                actor_id="cust_user_01",
                actor_email="layla.private@example.com",
                actor_role="customer",
                event_type="TRANSFER_BLOCKED",
                target_resource=f"account:{raw_acct}",
                status="DENIED",
                details={
                    "note": f"{raw_name} card {raw_card} National ID: {raw_nid_labeled} ssn {raw_nid_ssn}",
                    "account_number": raw_acct,
                    "national_id": raw_nid_ssn,
                    "card_number": raw_card,
                    "masked_account": "****1042",
                },
                chain_seq=999,
            )
        )
        await db.commit()
        break

    admin_headers = _auth("admin_pii_01", "admin", tenant)
    stepup = await client.post("/api/v1/admin/logs/step-up", headers={**admin_headers, "X-MFA-Code": "123456"})
    assert stepup.status_code == 200
    stepup_headers = {**admin_headers, "X-Logs-Stepup-Token": stepup.json()["data"]["stepup_token"]}
    for ep in (
        "/api/v1/admin/logs",
        "/api/v1/admin/transfers/tracking",
        "/api/v1/admin/agent-activity",
        "/api/v1/admin/limit-changes",
    ):
        res = await client.get(ep, headers=stepup_headers)
        assert res.status_code == 200
        body = json.dumps(res.json())
        assert raw_acct not in body, f"Unmasked account leaked in {ep}"
        assert raw_nid_ssn not in body, f"Unmasked SSN/NID leaked in {ep}"
        assert raw_nid_labeled not in body, f"Unmasked labeled NID leaked in {ep}"
        assert raw_card not in body, f"Unmasked card leaked in {ep}"
        assert raw_card_compact not in body, f"Unmasked compact card leaked in {ep}"
        assert raw_name not in body, f"Unmasked full name leaked in {ep}"
        assert "layla.private@example.com" not in body, f"Actor email leaked in {ep}"

    tracking_body = json.dumps((await client.get("/api/v1/admin/transfers/tracking", headers=admin_headers)).json())
    assert "****1042" in tracking_body
    assert "****2088" in tracking_body


@pytest.mark.asyncio
async def test_admin_logs_tracking_each_access_writes_audit_and_pagination_is_stable(client: AsyncClient) -> None:
    from app.core.database import get_db
    from app.main import app

    tenant = "tenant_logs_audit"
    admin_headers = _auth("admin_aud_01", "admin", tenant)

    now = datetime.now(UTC)
    async for db in app.dependency_overrides[get_db]():
        from app.models.tenant import Tenant

        db.add(Tenant(id=tenant, name="Logs Tenant", slug="logs-tenant", business_mode="hybrid"))
        await db.flush()
        prev_hash = "0" * 64
        for idx in range(5):
            entry = AuditLog(
                tenant_id=tenant,
                actor_id=f"user_{idx}",
                actor_email=f"user_{idx}@bank.local",
                actor_role="customer" if idx % 2 == 0 else "admin",
                event_type="LOGIN_SUCCESS" if idx < 3 else "LIMIT_REQUEST",
                target_resource=f"resource:{idx}",
                status="SUCCESS",
                prev_hash=prev_hash,
                chain_seq=idx + 1,
                created_at=now + timedelta(seconds=idx),
            )
            prev_hash = entry.event_hash
            db.add(entry)
        await db.commit()
        break

    # Paginate page 1 and page 2 deterministically with page_size=2
    stepup = await client.post("/api/v1/admin/logs/step-up", headers={**admin_headers, "X-MFA-Code": "123456"})
    assert stepup.status_code == 200
    stepup_headers = {**admin_headers, "X-Logs-Stepup-Token": stepup.json()["data"]["stepup_token"]}
    r_p1 = await client.get("/api/v1/admin/logs?page=1&page_size=2&actor_role=customer", headers=stepup_headers)
    r_p2 = await client.get("/api/v1/admin/logs?page=2&page_size=2&actor_role=customer", headers=stepup_headers)
    assert r_p1.status_code == 200
    assert r_p2.status_code == 200
    p1_ids = [item["id"] for item in r_p1.json()["data"]["items"]]
    p2_ids = [item["id"] for item in r_p2.json()["data"]["items"]]
    assert len(p1_ids) == 2
    assert len(p2_ids) == 1
    assert set(p1_ids).isdisjoint(set(p2_ids))

    # Access tracking, agent-activity, and limit-changes too
    assert (await client.get("/api/v1/admin/transfers/tracking?page=1&page_size=2", headers=stepup_headers)).status_code == 200
    assert (await client.get("/api/v1/admin/agent-activity?page=1&page_size=2", headers=stepup_headers)).status_code == 200
    limit_res = await client.get("/api/v1/admin/limit-changes?page=1&page_size=2", headers=stepup_headers)
    assert limit_res.status_code == 200
    assert len(limit_res.json()["data"]["items"]) == 2

    # Verify each access wrote an audit entry with admin identity and filter details
    async for db in app.dependency_overrides[get_db]():
        audits = (
            await db.execute(
                select(AuditLog).where(
                    AuditLog.tenant_id == tenant,
                    AuditLog.actor_id == "admin_aud_01",
                )
            )
        ).scalars().all()
        event_types = {a.event_type for a in audits}
        assert "ADMIN_LOGS_VIEW" in event_types
        assert "ADMIN_TRANSFER_TRACKING_VIEW" in event_types
        assert "ADMIN_AGENT_ACTIVITY_VIEW" in event_types
        assert "ADMIN_LIMIT_CHANGES_VIEW" in event_types
        logs_view = [a for a in audits if a.event_type == "ADMIN_LOGS_VIEW"][0]
        assert logs_view.details is not None
        assert logs_view.details["filters"]["actor_role"] == "customer"
        break

    # Hash chain must remain valid after all view audit writes
    verify_res = await client.get("/api/v1/audit/verify", headers=admin_headers)
    assert verify_res.status_code == 200
    assert verify_res.json()["data"]["valid"] is True
