"""Phase 3 tests: Masked server reports (users, transactions, chat metadata, logs) in CSV & PDF + audit trail."""

import csv
import io
import json
from datetime import UTC, datetime

import pytest
from httpx import AsyncClient
from pypdf import PdfReader
from sqlalchemy import select

from app.core.security import create_access_token, hash_password
from app.models.admin_settings import AdminGeneratedReport
from app.models.banking import BankAccount, BankTransaction
from app.models.conversation import Conversation, Message
from app.models.customer import Customer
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
async def test_reports_rbac_and_stepup_required(client: AsyncClient) -> None:
    tenant = "tenant_rep_rbac"
    assert (await client.get("/api/v1/admin/settings/reports/history")).status_code == 401
    assert (
        await client.post("/api/v1/admin/settings/reports/generate", json={"report_type": "users"})
    ).status_code == 401
    assert (
        await client.get("/api/v1/admin/settings/reports/export?report_type=users&format=csv")
    ).status_code == 401

    for role in ("customer", "employee", "risk_officer", "hr", "marketing"):
        hdrs = _auth(f"{role}_r1", role, tenant)
        assert (await client.get("/api/v1/admin/settings/reports/history", headers=hdrs)).status_code == 403
        assert (
            await client.post(
                "/api/v1/admin/settings/reports/generate",
                headers=hdrs,
                json={"report_type": "users"},
            )
        ).status_code == 403
        assert (
            await client.get("/api/v1/admin/settings/reports/export?report_type=users&format=csv", headers=hdrs)
        ).status_code == 403

    admin_hdrs = _auth("admin_r1", "admin", tenant)
    assert (await client.get("/api/v1/admin/settings/reports/history", headers=admin_hdrs)).status_code == 200
    assert (
        await client.post(
            "/api/v1/admin/settings/reports/generate",
            headers=admin_hdrs,
            json={"report_type": "users"},
        )
    ).status_code == 403
    assert (
        await client.get("/api/v1/admin/settings/reports/export?report_type=users&format=pdf", headers=admin_hdrs)
    ).status_code == 403


@pytest.mark.asyncio
async def test_all_four_masked_reports_csv_and_pdf_exclude_pii_and_audit(client: AsyncClient) -> None:
    from app.core.database import get_db
    from app.main import app

    tenant = "tenant_rep_data"
    other_tenant = "tenant_rep_other"

    secret_full_name = "Layla Secret FullName"
    secret_staff_name = "Tariq Officer FullName"
    secret_email = "layla.private.customer@example.com"
    secret_nid = "NID-88442299"
    secret_acct = "4000123456789012"
    secret_card = "4532015112830366"
    secret_chat_text = "SECRET_CHAT_MESSAGE_PIN_9988"
    secret_chat_summary = "SECRET_SUMMARY_TEXT_NEVER_EXPORT"

    async for db in app.dependency_overrides[get_db]():
        db.add(Tenant(id=tenant, name="Reports Bank", slug="reports-bank", business_mode="banking"))
        db.add(Tenant(id=other_tenant, name="Other Reports Bank", slug="other-rep", business_mode="banking"))
        db.add(
            User(
                id="user_rep_1",
                tenant_id=tenant,
                email=secret_email,
                hashed_password=hash_password("StrongPass123!"),
                full_name=secret_staff_name,
                role="customer",
                is_active=True,
            )
        )
        db.add(
            User(
                id="user_other_rep",
                tenant_id=other_tenant,
                email="other.secret.leak@example.com",
                hashed_password=hash_password("StrongPass123!"),
                full_name="Other Tenant Leak",
                role="customer",
                is_active=True,
            )
        )
        db.add(
            Customer(
                id="cust_rep_1",
                tenant_id=tenant,
                external_id="user_rep_1",
                name=secret_full_name,
                email=secret_email,
                phone="+249912345678",
                tier="premier",
                profile_metadata={"national_id": secret_nid, "national_id_masked": "***-**-2299"},
            )
        )
        db.add(
            BankAccount(
                id="acct_rep_1",
                tenant_id=tenant,
                customer_id="cust_rep_1",
                account_number_masked="****1042",
                account_number_hash="hash_1042",
                account_type="checking",
                currency="USD",
                balance_minor=250_000,
                status="active",
            )
        )
        db.add(
            BankTransaction(
                id="tx_rep_1",
                tenant_id=tenant,
                account_id="acct_rep_1",
                customer_id="cust_rep_1",
                tx_type="debit",
                amount_minor=15_000,
                currency="USD",
                description=f"Transfer for {secret_full_name} acct {secret_acct} card {secret_card} {secret_nid}",
                counterparty_masked="****9999",
                occurred_at=datetime.now(UTC),
            )
        )
        db.add(
            BankTransaction(
                id="tx_rep_2",
                tenant_id=tenant,
                account_id="acct_rep_1",
                customer_id="cust_rep_1",
                tx_type="credit",
                amount_minor=50_000,
                currency="EUR",
                description="Payroll credit",
                counterparty_masked="****8888",
                occurred_at=datetime.now(UTC),
            )
        )
        db.add(
            Conversation(
                id="conv_rep_1",
                tenant_id=tenant,
                customer_id="cust_rep_1",
                channel="web",
                status="active",
                summary=secret_chat_summary,
            )
        )
        db.add(
            Message(
                id="msg_rep_1",
                tenant_id=tenant,
                conversation_id="conv_rep_1",
                sender_type="customer",
                content=secret_chat_text,
                is_flagged=True,
            )
        )
        db.add(
            Message(
                id="msg_rep_2",
                tenant_id=tenant,
                conversation_id="conv_rep_1",
                sender_type="ai_agent",
                content="AI response text that must also stay excluded",
                is_flagged=False,
            )
        )
        db.add(
            AuditLog(
                tenant_id=tenant,
                actor_id="admin_seed",
                actor_email="admin@example.com",
                actor_role="admin",
                event_type="CUSTOM_SEED_EVENT",
                target_resource=f"customer:{secret_full_name}:acct:{secret_acct}",
                status="SUCCESS",
                details={"nid": secret_nid},
                chain_seq=1,
            )
        )
        await db.commit()
        break

    admin_hdrs = await _stepup(client, _auth("admin_rep_01", "admin", tenant))
    sensitive_values = (
        secret_full_name,
        secret_staff_name,
        secret_email,
        secret_nid,
        secret_acct,
        secret_card,
        secret_chat_text,
        secret_chat_summary,
        "other.secret.leak@example.com",
    )

    def _assert_no_pii(payload_text: str) -> None:
        for secret in sensitive_values:
            assert secret not in payload_text, f"Sensitive value leaked in report: {secret}"

    # 1. Users report (CSV + PDF + JSON preview with role filter)
    r_users_csv = await client.get(
        "/api/v1/admin/settings/reports/export?report_type=users&format=csv&role=customer",
        headers=admin_hdrs,
    )
    assert r_users_csv.status_code == 200
    assert r_users_csv.headers["x-report-generated-by"] == "admin_rep_01"
    assert r_users_csv.headers["x-report-row-count"] == "1"
    assert '"role": "customer"' in r_users_csv.headers["x-report-filters"]
    csv_text = r_users_csv.text
    _assert_no_pii(csv_text)
    assert "la***@example.com" in csv_text
    parsed_users = list(csv.DictReader(io.StringIO(csv_text)))
    assert len(parsed_users) == 1
    assert parsed_users[0]["role"] == "customer"

    # 2. Transactions report (PDF + CSV with tx_type filter)
    r_tx_pdf = await client.get(
        "/api/v1/admin/settings/reports/export?report_type=transactions&format=pdf&tx_type=debit",
        headers=admin_hdrs,
    )
    assert r_tx_pdf.status_code == 200
    assert r_tx_pdf.headers["content-type"].startswith("application/pdf")
    assert r_tx_pdf.headers["x-report-row-count"] == "1"
    pdf_reader = PdfReader(io.BytesIO(r_tx_pdf.content))
    pdf_text = "\n".join((page.extract_text() or "") for page in pdf_reader.pages)
    _assert_no_pii(pdf_text)
    assert "****1042" in pdf_text
    assert "admin_rep_01" in pdf_text

    # 3. Chat history metadata report (CSV + JSON preview): only counts & dates, zero message text
    r_chat_preview = await client.post(
        "/api/v1/admin/settings/reports/generate",
        headers=admin_hdrs,
        json={"report_type": "chat_history", "filters": {"channel": "web"}},
    )
    assert r_chat_preview.status_code == 200
    chat_json_str = json.dumps(r_chat_preview.json())
    _assert_no_pii(chat_json_str)
    chat_data = r_chat_preview.json()["data"]
    assert chat_data["report"]["row_count"] == 1
    assert chat_data["report"]["generated_by_user_id"] == "admin_rep_01"
    assert chat_data["rows"][0]["message_count"] == 2
    assert chat_data["rows"][0]["flagged_count"] == 1

    # 4. Log entries report (PDF): target_resource redacted
    r_logs_pdf = await client.get(
        "/api/v1/admin/settings/reports/export?report_type=logs&format=pdf&event_type=CUSTOM_SEED_EVENT",
        headers=admin_hdrs,
    )
    assert r_logs_pdf.status_code == 200
    logs_pdf_text = "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(r_logs_pdf.content)).pages)
    _assert_no_pii(logs_pdf_text)
    assert "CUSTOM_SEED_EVENT" in logs_pdf_text

    # 5. Report history endpoint shows all 4 generated reports + metadata
    r_hist = await client.get("/api/v1/admin/settings/reports/history", headers=admin_hdrs)
    assert r_hist.status_code == 200
    hist_items = r_hist.json()["data"]["items"]
    assert len(hist_items) == 4
    assert {item["report_type"] for item in hist_items} == {"users", "transactions", "chat_history", "logs"}

    # 6. Verify DB AdminGeneratedReport records and AuditLog generation entries + chain validity
    async for db in app.dependency_overrides[get_db]():
        db_reports = (
            await db.execute(select(AdminGeneratedReport).where(AdminGeneratedReport.tenant_id == tenant))
        ).scalars().all()
        assert len(db_reports) == 4
        audit_rows = (
            await db.execute(
                select(AuditLog).where(
                    AuditLog.tenant_id == tenant,
                    AuditLog.event_type == "ADMIN_SETTINGS_REPORT_GENERATED",
                )
            )
        ).scalars().all()
        assert len(audit_rows) == 4
        break

    verify_res = await client.get("/api/v1/audit/verify", headers=admin_hdrs)
    assert verify_res.status_code == 200
    assert verify_res.json()["data"]["valid"] is True
