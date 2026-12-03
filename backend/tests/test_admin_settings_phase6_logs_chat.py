"""Phase 6 tests: Read-only masked paginated log view (no raw download), no direct file routes, chat history metadata default, separate step-up + stated reason unmask."""

import json

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from starlette.routing import Mount

from app.core.security import create_access_token
from app.models.banking import BankAccount
from app.models.conversation import Conversation, Message
from app.models.customer import Customer
from app.models.enterprise import AuditLog
from app.models.tenant import Tenant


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
async def test_phase6_rbac_no_direct_log_or_storage_file_routes(client: AsyncClient) -> None:
    from app.main import app

    # 1. No route or mount serves a log or storage_data directory directly
    static_mounts = [
        rt for rt in app.routes if isinstance(rt, Mount) and any(k in rt.path.lower() for k in ("log", "storage"))
    ]
    assert static_mounts == []

    for direct_path in (
        "/logs/app.log",
        "/storage_data/backups/primary/test.bak.enc",
        "/storage_data/copies/logs/siem_archive/test.logcopy.enc",
        "/api/v1/admin/settings/logs/download",
        "/api/v1/admin/settings/logs/raw",
        "/api/v1/admin/logs/download",
    ):
        res = await client.get(direct_path)
        assert res.status_code == 404, f"Expected 404 for {direct_path}, got {res.status_code}"

    # 2. Non-admin roles get 403 on log view & chat history endpoints
    tenant = "tenant_p6_rbac"
    for role in ("customer", "employee", "risk_officer", "hr", "marketing"):
        hdrs = _auth(f"{role}_p6", role, tenant)
        assert (await client.get("/api/v1/admin/settings/logs/view", headers=hdrs)).status_code == 403
        assert (await client.get("/api/v1/admin/settings/chat-history", headers=hdrs)).status_code == 403
        assert (
            await client.post(
                "/api/v1/admin/settings/chat-history/step-up",
                headers=hdrs,
                json={"mfa_code": "654321", "reason": "Unauthorized role check"},
            )
        ).status_code == 403
        assert (
            await client.post(
                "/api/v1/admin/settings/chat-history/conv-1/unmask",
                headers=hdrs,
                json={"reason": "Unauthorized role check"},
            )
        ).status_code == 403

    # 3. Admin without logs step-up gets 403 on logs/view
    admin_hdrs = _auth("admin_p6", "admin", tenant)
    assert (await client.get("/api/v1/admin/settings/logs/view", headers=admin_hdrs)).status_code == 403


@pytest.mark.asyncio
async def test_phase6_masked_log_view_and_chat_history_metadata_vs_stated_reason_unmask(
    client: AsyncClient,
) -> None:
    from app.core.database import get_db
    from app.main import app

    tenant = "tenant_p6_data"
    secret_acct = "4000998877665544"
    secret_name = "Tariq Unmasked FullName"
    secret_chat_msg = "PRIVATE_CHAT_MSG_MY_ACCOUNT_PROBLEM_XYZ"
    secret_chat_reply = "AI_REPLY_SECRET_CONTENT_ABC"
    stated_reason = "Investigating escalated wire fraud ticket #FR-2026-09"

    async for db in app.dependency_overrides[get_db]():
        db.add(Tenant(id=tenant, name="Phase6 Bank", slug="phase6-bank", business_mode="banking"))
        db.add(
            Customer(
                id="cust_p6",
                tenant_id=tenant,
                name=secret_name,
                tier="standard",
            )
        )
        db.add(
            BankAccount(
                id="acct_p6",
                tenant_id=tenant,
                customer_id="cust_p6",
                account_number_masked="****5544",
                account_number_hash="hash_5544",
                account_type="checking",
                currency="USD",
                balance_minor=10_000,
                status="active",
            )
        )
        db.add(
            AuditLog(
                tenant_id=tenant,
                actor_id="emp_p6",
                actor_email="emp@example.com",
                actor_role="employee",
                event_type="WIRE_CHECK",
                target_resource=f"customer:{secret_name}:acct:{secret_acct}",
                status="SUCCESS",
                details={"info": "ok"},
                chain_seq=1,
            )
        )
        db.add(
            Conversation(
                id="conv_p6_1",
                tenant_id=tenant,
                customer_id="cust_p6",
                channel="web",
                status="escalated",
                summary="Escalated fraud summary that must not appear in metadata view",
            )
        )
        db.add(
            Message(
                id="msg_p6_1",
                tenant_id=tenant,
                conversation_id="conv_p6_1",
                sender_type="customer",
                content=secret_chat_msg,
                is_flagged=True,
            )
        )
        db.add(
            Message(
                id="msg_p6_2",
                tenant_id=tenant,
                conversation_id="conv_p6_1",
                sender_type="ai_agent",
                content=secret_chat_reply,
                is_flagged=False,
            )
        )
        await db.commit()
        break

    logs_hdrs = await _stepup(client, _auth("admin_p6_1", "admin", tenant))

    # 1. Paginated read-only masked log view: no full acct/name, no Content-Disposition attachment
    r_logs = await client.get("/api/v1/admin/settings/logs/view?page=1&page_size=10", headers=logs_hdrs)
    assert r_logs.status_code == 200
    assert "content-disposition" not in r_logs.headers
    logs_raw = json.dumps(r_logs.json())
    assert secret_acct not in logs_raw
    assert secret_name not in logs_raw
    assert any(item["event"] == "WIRE_CHECK" for item in r_logs.json()["data"]["items"])

    # 2. Default chat history returns ONLY metadata counts & dates; ZERO message text or summary
    r_chat_meta = await client.get("/api/v1/admin/settings/chat-history", headers=logs_hdrs)
    assert r_chat_meta.status_code == 200
    meta_raw = json.dumps(r_chat_meta.json())
    assert secret_chat_msg not in meta_raw
    assert secret_chat_reply not in meta_raw
    assert "Escalated fraud summary" not in meta_raw
    items = r_chat_meta.json()["data"]["items"]
    assert len(items) == 1
    assert items[0]["conversation_id"] == "conv_p6_1"
    assert items[0]["message_count"] == 2
    assert items[0]["flagged_count"] == 1
    assert items[0]["first_message_at"] is not None
    assert items[0]["last_message_at"] is not None

    # 3. General logs step-up token CANNOT unmask chat history text (must use separate step-up)
    r_wrong_tok = await client.post(
        "/api/v1/admin/settings/chat-history/conv_p6_1/unmask",
        headers={**logs_hdrs, "X-Chat-Unmask-Token": logs_hdrs["X-Logs-Stepup-Token"]},
        json={"reason": stated_reason},
    )
    assert r_wrong_tok.status_code == 403

    # Short/missing reason on chat step-up is refused
    r_short_reason = await client.post(
        "/api/v1/admin/settings/chat-history/step-up",
        headers=logs_hdrs,
        json={"mfa_code": "654321", "reason": "too short"},
    )
    assert r_short_reason.status_code == 400

    # 4. Complete separate chat step-up with valid MFA & stated reason -> unmask succeeds and logs reason
    r_chat_stepup = await client.post(
        "/api/v1/admin/settings/chat-history/step-up",
        headers=logs_hdrs,
        json={"mfa_code": "654321", "reason": stated_reason},
    )
    assert r_chat_stepup.status_code == 200
    chat_tok = r_chat_stepup.json()["data"]["chat_stepup_token"]

    r_unmask = await client.post(
        "/api/v1/admin/settings/chat-history/conv_p6_1/unmask",
        headers={**logs_hdrs, "X-Chat-Unmask-Token": chat_tok},
        json={"reason": stated_reason},
    )
    assert r_unmask.status_code == 200
    unmask_data = r_unmask.json()["data"]
    assert unmask_data["stated_reason"] == stated_reason
    assert len(unmask_data["messages"]) == 2
    contents = [m["content"] for m in unmask_data["messages"]]
    assert secret_chat_msg in contents
    assert secret_chat_reply in contents

    # 5. Audit logs record view, denied unmask, step-up, and unmasked view with stated reason
    async for db in app.dependency_overrides[get_db]():
        audits = (
            await db.execute(select(AuditLog).where(AuditLog.tenant_id == tenant))
        ).scalars().all()
        events = {a.event_type for a in audits}
        assert "ADMIN_SETTINGS_LOG_FILE_VIEW" in events
        assert "ADMIN_SETTINGS_CHAT_HISTORY_VIEW" in events
        assert "ADMIN_SETTINGS_CHAT_UNMASKED_DENIED" in events
        assert "ADMIN_SETTINGS_CHAT_UNMASK_STEPUP_SUCCESS" in events
        assert "ADMIN_SETTINGS_CHAT_UNMASKED_VIEW" in events
        unmask_audits = [a for a in audits if a.event_type == "ADMIN_SETTINGS_CHAT_UNMASKED_VIEW"]
        assert len(unmask_audits) == 1
        assert (unmask_audits[0].details or {}).get("stated_reason") == stated_reason
        break

    verify_res = await client.get("/api/v1/audit/verify", headers=logs_hdrs)
    assert verify_res.status_code == 200
    assert verify_res.json()["data"]["valid"] is True
