"""Phase 5 tests: Allow-listed encrypted DB/log copy, live DB move refusal, path escape denial, and audit."""

from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from httpx import AsyncClient
from sqlalchemy import select

from app.core.config import settings
from app.core.log_crypto import get_log_encryption_key
from app.core.security import create_access_token
from app.models.admin_settings import AdminDataCopyRecord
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
async def test_copy_rbac_stepup_allowlist_and_live_db_move_refused(
    client: AsyncClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_copy_dir = tmp_path / "db_copy"
    log_copy_dir = tmp_path / "log_copy"
    monkeypatch.setitem(settings.DATABASE_COPY_TARGETS, "dr_replica_staging", str(db_copy_dir))
    monkeypatch.setitem(settings.LOG_COPY_TARGETS, "siem_archive", str(log_copy_dir))

    tenant = "tenant_copy_rbac"

    assert (await client.get("/api/v1/admin/settings/copy/targets")).status_code == 401
    assert (await client.get("/api/v1/admin/settings/copy/history")).status_code == 401
    assert (
        await client.post(
            "/api/v1/admin/settings/copy/execute",
            json={"resource_type": "database", "action": "copy", "target_name": "dr_replica_staging"},
        )
    ).status_code == 401

    for role in ("customer", "employee", "risk_officer", "hr", "marketing"):
        hdrs = _auth(f"{role}_c1", role, tenant)
        assert (await client.get("/api/v1/admin/settings/copy/targets", headers=hdrs)).status_code == 403
        assert (await client.get("/api/v1/admin/settings/copy/history", headers=hdrs)).status_code == 403
        assert (
            await client.post(
                "/api/v1/admin/settings/copy/execute",
                headers=hdrs,
                json={"resource_type": "database", "action": "copy", "target_name": "dr_replica_staging"},
            )
        ).status_code == 403

    admin_hdrs = _auth("admin_c1", "admin", tenant)
    assert (await client.get("/api/v1/admin/settings/copy/targets", headers=admin_hdrs)).status_code == 200
    # Step-up required before copying/moving data
    assert (
        await client.post(
            "/api/v1/admin/settings/copy/execute",
            headers=admin_hdrs,
            json={"resource_type": "database", "action": "copy", "target_name": "dr_replica_staging"},
        )
    ).status_code == 403

    stepup_hdrs = await _stepup(client, admin_hdrs)

    # 1. Path outside allow-list / traversal / free-typed destination_path refused
    for bad_payload in (
        {"resource_type": "database", "action": "copy", "target_name": "/tmp/evil_export"},
        {"resource_type": "database", "action": "copy", "target_name": "../escape"},
        {
            "resource_type": "logs",
            "action": "copy",
            "target_name": "siem_archive",
            "destination_path": "/tmp/custom_free_path",
        },
    ):
        r_bad = await client.post("/api/v1/admin/settings/copy/execute", headers=stepup_hdrs, json=bad_payload)
        assert r_bad.status_code == 400

    # 2. Live database move strictly refused with 409 and audited
    r_move = await client.post(
        "/api/v1/admin/settings/copy/execute",
        headers=stepup_hdrs,
        json={"resource_type": "database", "action": "move", "target_name": "dr_replica_staging"},
    )
    assert r_move.status_code == 409
    assert "RUNBOOK.md" in r_move.json()["error"]["message"]


@pytest.mark.asyncio
async def test_database_and_logs_copy_encrypted_at_rest_and_audited(
    client: AsyncClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.core.database import get_db
    from app.main import app

    db_copy_dir = tmp_path / "db_copy_enc"
    log_copy_dir = tmp_path / "log_copy_enc"
    monkeypatch.setitem(settings.DATABASE_COPY_TARGETS, "dr_replica_staging", str(db_copy_dir))
    monkeypatch.setitem(settings.LOG_COPY_TARGETS, "siem_archive", str(log_copy_dir))
    monkeypatch.setenv("LOG_ENCRYPTION_KEY", Fernet.generate_key().decode())

    tenant = "tenant_copy_enc"
    secret_audit_note = "CONFIDENTIAL_LOG_COPY_SECRET_776655"

    async for db in app.dependency_overrides[get_db]():
        db.add(Tenant(id=tenant, name="Copy Bank", slug="copy-bank", business_mode="banking"))
        db.add(
            AuditLog(
                tenant_id=tenant,
                actor_id="admin_seed",
                actor_email="admin@example.com",
                actor_role="admin",
                event_type="COPY_SEED_EVENT",
                target_resource="account:4000123456789012",
                status="SUCCESS",
                details={"note": secret_audit_note},
                chain_seq=1,
            )
        )
        await db.commit()
        break

    admin_hdrs = await _stepup(client, _auth("admin_c2", "admin", tenant))

    # 1. Encrypted database copy to allow-listed target
    r_db_copy = await client.post(
        "/api/v1/admin/settings/copy/execute",
        headers=admin_hdrs,
        json={"resource_type": "database", "action": "copy", "target_name": "dr_replica_staging"},
    )
    assert r_db_copy.status_code == 200
    db_item = r_db_copy.json()["data"]
    assert db_item["status"] == "COMPLETED"
    assert db_item["is_encrypted"] is True
    assert db_item["row_count"] >= 2

    db_files = list(db_copy_dir.glob("*.dbcopy.enc"))
    assert len(db_files) == 1
    db_raw = db_files[0].read_bytes()
    assert b"Copy Bank" not in db_raw
    assert secret_audit_note.encode("utf-8") not in db_raw
    # Decrypts only with log encryption key
    Fernet(get_log_encryption_key()).decrypt(db_raw)

    # 2. Encrypted logs copy to allow-listed target (redacted + encrypted)
    r_log_copy = await client.post(
        "/api/v1/admin/settings/copy/execute",
        headers=admin_hdrs,
        json={"resource_type": "logs", "action": "copy", "target_name": "siem_archive"},
    )
    assert r_log_copy.status_code == 200
    log_item = r_log_copy.json()["data"]
    assert log_item["status"] == "COMPLETED"
    assert log_item["is_encrypted"] is True
    assert log_item["row_count"] >= 2

    log_files = list(log_copy_dir.glob("*.logcopy.enc"))
    assert len(log_files) == 1
    log_raw = log_files[0].read_bytes()
    assert secret_audit_note.encode("utf-8") not in log_raw
    assert b"4000123456789012" not in log_raw

    # 3. Copy history & audit logs recorded
    r_hist = await client.get("/api/v1/admin/settings/copy/history", headers=admin_hdrs)
    assert r_hist.status_code == 200
    assert len(r_hist.json()["data"]["items"]) == 2

    async for db in app.dependency_overrides[get_db]():
        recs = (
            await db.execute(select(AdminDataCopyRecord).where(AdminDataCopyRecord.tenant_id == tenant))
        ).scalars().all()
        assert len(recs) == 2
        events = (
            await db.execute(select(AuditLog.event_type).where(AuditLog.tenant_id == tenant))
        ).scalars().all()
        assert "ADMIN_SETTINGS_DATABASE_COPIED" in events
        assert "ADMIN_SETTINGS_LOGS_COPIED" in events
        assert "ADMIN_SETTINGS_COPY_HISTORY_VIEW" in events
        break

    verify_res = await client.get("/api/v1/audit/verify", headers=admin_hdrs)
    assert verify_res.status_code == 200
    assert verify_res.json()["data"]["valid"] is True
