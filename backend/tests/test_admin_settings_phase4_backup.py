"""Phase 4 tests: Encrypted database backup, temporary DB restore verification, failure marking, and audit."""

from datetime import UTC, datetime
from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from httpx import AsyncClient
from sqlalchemy import select

from app.core.config import settings
from app.core.security import create_access_token, hash_password
from app.models.backup import BackupRecord, RestoreDrill
from app.models.banking import BankAccount, BankTransaction
from app.models.customer import Customer
from app.models.enterprise import AuditLog
from app.models.tenant import Tenant
from app.models.user import User
from app.services.infrastructure.admin_settings_backup import AdminSettingsBackupService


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
async def test_backup_rbac_stepup_target_allowlist_and_unencrypted_refused(
    client: AsyncClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(settings.BACKUP_TARGETS, "local_primary", str(tmp_path / "bkp_primary"))
    tenant = "tenant_bkp_rbac"

    assert (await client.get("/api/v1/admin/settings/backup/targets")).status_code == 401
    assert (await client.get("/api/v1/admin/settings/backup/history")).status_code == 401
    assert (
        await client.post("/api/v1/admin/settings/backup/run", json={"target_name": "local_primary"})
    ).status_code == 401

    for role in ("customer", "employee", "risk_officer", "hr", "marketing"):
        hdrs = _auth(f"{role}_b1", role, tenant)
        assert (await client.get("/api/v1/admin/settings/backup/targets", headers=hdrs)).status_code == 403
        assert (await client.get("/api/v1/admin/settings/backup/history", headers=hdrs)).status_code == 403
        assert (
            await client.post(
                "/api/v1/admin/settings/backup/run",
                headers=hdrs,
                json={"target_name": "local_primary"},
            )
        ).status_code == 403

    admin_hdrs = _auth("admin_b1", "admin", tenant)
    assert (await client.get("/api/v1/admin/settings/backup/targets", headers=admin_hdrs)).status_code == 200
    # Step-up required before triggering backup
    assert (
        await client.post(
            "/api/v1/admin/settings/backup/run",
            headers=admin_hdrs,
            json={"target_name": "local_primary"},
        )
    ).status_code == 403

    stepup_hdrs = await _stepup(client, admin_hdrs)

    # Unencrypted backup refused with 400 and audited
    r_unenc = await client.post(
        "/api/v1/admin/settings/backup/run",
        headers=stepup_hdrs,
        json={"target_name": "local_primary", "encrypt": False},
    )
    assert r_unenc.status_code == 400
    assert "unencrypted" in r_unenc.json()["error"]["message"].lower()

    # Unknown / free-typed path target refused with 400
    r_bad_target = await client.post(
        "/api/v1/admin/settings/backup/run",
        headers=stepup_hdrs,
        json={"target_name": "/tmp/arbitrary/path", "encrypt": True},
    )
    assert r_bad_target.status_code == 400


@pytest.mark.asyncio
async def test_encrypted_backup_runs_real_temp_restore_and_marks_failed_when_restore_fails(
    client: AsyncClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.core.database import get_db
    from app.main import app

    backup_dir = tmp_path / "bkp_primary"
    monkeypatch.setitem(settings.BACKUP_TARGETS, "local_primary", str(backup_dir))
    monkeypatch.setenv("LOG_ENCRYPTION_KEY", Fernet.generate_key().decode())

    tenant = "tenant_bkp_e2e"
    secret_sentinel = "SENSITIVE_CUSTOMER_DATA_BACKUP_CHECK_98765432"

    async for db in app.dependency_overrides[get_db]():
        db.add(Tenant(id=tenant, name="Backup Bank", slug="backup-bank", business_mode="banking"))
        db.add(
            User(
                id="user_bkp_1",
                tenant_id=tenant,
                email="bkp.customer@example.com",
                hashed_password=hash_password("StrongPass123!"),
                full_name="Backup Test User",
                role="customer",
                is_active=True,
            )
        )
        db.add(
            Customer(
                id="cust_bkp_1",
                tenant_id=tenant,
                external_id="user_bkp_1",
                name=secret_sentinel,
                tier="standard",
            )
        )
        db.add(
            BankAccount(
                id="acct_bkp_1",
                tenant_id=tenant,
                customer_id="cust_bkp_1",
                account_number_masked="****4455",
                account_number_hash="hash_4455",
                account_type="checking",
                currency="USD",
                balance_minor=75_000,
                status="active",
            )
        )
        db.add(
            BankTransaction(
                id="tx_bkp_1",
                tenant_id=tenant,
                account_id="acct_bkp_1",
                customer_id="cust_bkp_1",
                tx_type="credit",
                amount_minor=75_000,
                currency="USD",
                description="Initial deposit",
                occurred_at=datetime.now(UTC),
            )
        )
        await db.commit()
        break

    admin_hdrs = await _stepup(client, _auth("admin_bkp_1", "admin", tenant))

    # 1. Run real encrypted backup + temporary SQLite DB restore verification
    r_ok = await client.post(
        "/api/v1/admin/settings/backup/run",
        headers=admin_hdrs,
        json={"target_name": "local_primary", "encrypt": True, "notes": "Nightly pre-release backup"},
    )
    assert r_ok.status_code == 200
    ok_data = r_ok.json()["data"]
    assert ok_data["status"] == "COMPLETED"
    assert ok_data["restore_status"] == "SUCCESS"
    assert ok_data["is_encrypted"] is True
    assert ok_data["checksum_verified"] is True
    assert ok_data["tables_validated"] > 0
    assert ok_data["records_validated"] >= 5

    # Verify raw snapshot file exists, is encrypted, and contains NO readable plaintext
    files = list(backup_dir.glob("*.bak.enc"))
    assert len(files) == 1
    raw_disk_bytes = files[0].read_bytes()
    assert secret_sentinel.encode("utf-8") not in raw_disk_bytes
    assert b"Initial deposit" not in raw_disk_bytes

    # 2. Failed restore test MUST mark the backup FAILED (never COMPLETED) and audit both
    def _failing_restore(**kwargs: object) -> None:
        raise RuntimeError("Simulated temporary DB restore checksum mismatch")

    monkeypatch.setattr(AdminSettingsBackupService, "_verify_restore_in_temp_db", _failing_restore)

    r_fail = await client.post(
        "/api/v1/admin/settings/backup/run",
        headers=admin_hdrs,
        json={"target_name": "local_primary", "encrypt": True, "notes": "Corrupt restore test"},
    )
    assert r_fail.status_code == 200
    fail_data = r_fail.json()["data"]
    assert fail_data["status"] == "FAILED"
    assert fail_data["restore_status"] == "FAILED"
    assert fail_data["checksum_verified"] is False
    assert "Simulated temporary DB restore checksum mismatch" in (fail_data["drill_notes"] or "")

    # Verify persisted BackupRecord, RestoreDrill, and AuditLog records
    async for db in app.dependency_overrides[get_db]():
        bkp_ok = (await db.execute(select(BackupRecord).where(BackupRecord.id == ok_data["id"]))).scalar_one()
        assert bkp_ok.status == "COMPLETED"
        bkp_fail = (await db.execute(select(BackupRecord).where(BackupRecord.id == fail_data["id"]))).scalar_one()
        assert bkp_fail.status == "FAILED"

        drill_fail = (
            await db.execute(select(RestoreDrill).where(RestoreDrill.backup_id == fail_data["id"]))
        ).scalar_one()
        assert drill_fail.status == "FAILED"

        audit_events = (
            await db.execute(select(AuditLog.event_type, AuditLog.status).where(AuditLog.tenant_id == tenant))
        ).all()
        event_pairs = {(ev, st) for ev, st in audit_events}
        assert ("ADMIN_SETTINGS_BACKUP_CREATED", "SUCCESS") in event_pairs
        assert ("ADMIN_SETTINGS_BACKUP_RESTORE_TEST", "SUCCESS") in event_pairs
        assert ("ADMIN_SETTINGS_BACKUP_FAILED", "FAILED") in event_pairs
        assert ("ADMIN_SETTINGS_BACKUP_RESTORE_TEST", "FAILED") in event_pairs
        break

    r_verify = await client.get("/api/v1/audit/verify", headers=admin_hdrs)
    assert r_verify.status_code == 200
    assert r_verify.json()["data"]["valid"] is True
