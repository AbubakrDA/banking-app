import json
import pathlib
import time
from datetime import UTC, datetime, timedelta

import pytest
from cryptography.fernet import Fernet
from httpx import AsyncClient
from sqlalchemy import select, text

from app.core.auth import AuthenticatedUser
from app.core.config import settings
from app.core.log_crypto import decrypt_str, encrypt_str
from app.core.security import create_access_token
from app.models.enterprise import AuditLog
from app.models.tenant import Tenant
from app.models.tool import ToolExecution
from app.services.infrastructure.admin_logs import (
    issue_logs_stepup_token,
    verify_logs_stepup_token,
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
async def test_logs_admin_only_and_risk_officer_limited_to_transfer_tracking(client: AsyncClient) -> None:
    tenant = "tenant_sec_rbac"
    risk_headers = _auth("risk_sec_01", "risk_officer", tenant)
    admin_headers = _auth("admin_sec_01", "admin", tenant)

    assert (await client.get("/api/v1/admin/logs", headers=risk_headers)).status_code == 403
    assert (await client.get("/api/v1/admin/agent-activity", headers=risk_headers)).status_code == 403
    assert (await client.get("/api/v1/admin/limit-changes", headers=risk_headers)).status_code == 403
    assert (await client.get("/api/v1/audit", headers=risk_headers)).status_code == 403
    assert (await client.get("/api/v1/admin/transfers/tracking", headers=risk_headers)).status_code == 200

    # Admin without MFA step-up gets 403
    assert (await client.get("/api/v1/admin/logs", headers=admin_headers)).status_code == 403
    assert (await client.get("/api/v1/admin/agent-activity", headers=admin_headers)).status_code == 403

    # Bad / short MFA code refused
    bad_stepup = await client.post("/api/v1/admin/logs/step-up", headers={**admin_headers, "X-MFA-Code": "123"})
    assert bad_stepup.status_code == 403

    # Valid MFA step-up grants access
    ok_stepup = await client.post("/api/v1/admin/logs/step-up", headers={**admin_headers, "X-MFA-Code": "654321"})
    assert ok_stepup.status_code == 200
    stepup_token = ok_stepup.json()["data"]["stepup_token"]
    assert ok_stepup.json()["data"]["idle_timeout_minutes"] == settings.LOGS_STEPUP_IDLE_TIMEOUT_MINUTES

    stepup_headers = {**admin_headers, "X-Logs-Stepup-Token": stepup_token}
    assert (await client.get("/api/v1/admin/logs", headers=stepup_headers)).status_code == 200
    assert (await client.get("/api/v1/admin/agent-activity", headers=stepup_headers)).status_code == 200
    assert (await client.get("/api/v1/admin/transfers/tracking", headers=admin_headers)).status_code == 200
    assert (await client.get("/api/v1/audit", headers=admin_headers)).status_code == 200


@pytest.mark.asyncio
async def test_logs_stepup_session_expires_after_configurable_idle_timeout(client: AsyncClient) -> None:
    user = AuthenticatedUser("admin_idle_01", "admin_idle_01@bank.local", "admin", "tenant_idle")
    now = int(time.time())
    expired_token = issue_logs_stepup_token(user, idle_timeout_minutes=1, now_ts=now - 120)
    assert verify_logs_stepup_token(expired_token, user, now_ts=now) is False

    admin_headers = _auth("admin_idle_01", "admin", "tenant_idle")
    res = await client.get(
        "/api/v1/admin/logs",
        headers={**admin_headers, "X-Logs-Stepup-Token": expired_token},
    )
    assert res.status_code == 403


@pytest.mark.asyncio
async def test_no_direct_file_access_to_logs_or_storage_data(client: AsyncClient) -> None:
    for path in (
        "/logs/app.log",
        "/logs/audit.log",
        "/log/audit.log",
        "/audit.log",
        "/storage_data/",
        "/storage_data/audit.log",
        "/backend/storage_data/audit.log",
        "/app/storage_data/audit.log",
    ):
        res = await client.get(path)
        assert res.status_code == 404, f"Expected 404 for {path}, got {res.status_code}"


@pytest.mark.asyncio
async def test_log_fields_encrypted_at_rest_and_unreadable_without_env_key(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.core.database import get_db
    from app.main import app

    env_key = Fernet.generate_key().decode()
    monkeypatch.setenv("LOG_ENCRYPTION_KEY", env_key)

    tenant = "tenant_enc_01"
    secret_payload = "top_secret_account_99887766"
    secret_error = "internal_trace_secret_55443322"

    async for db in app.dependency_overrides[get_db]():
        db.add(Tenant(id=tenant, name="Enc Tenant", slug="enc-tenant", business_mode="hybrid"))
        await db.flush()
        db.add(
            AuditLog(
                tenant_id=tenant,
                actor_id="admin_enc",
                actor_email="admin_enc@bank.local",
                actor_role="admin",
                event_type="ENC_TEST_EVENT",
                target_resource="admin:enc",
                status="SUCCESS",
                details={"request_secret": secret_payload},
                chain_seq=1,
            )
        )
        db.add(
            ToolExecution(
                id="tool_enc_01",
                tenant_id=tenant,
                tool_name="get_balances",
                caller_agent="accounts_agent",
                caller_id="cust_01",
                status="failed",
                input_parameters={"secret_input": secret_payload},
                raw_result={"secret_output": secret_payload},
                error_message=secret_error,
                duration_ms=5.0,
            )
        )
        await db.commit()

        # Raw SQL values stored in DB must be encrypted ciphertext, not readable plaintext
        raw_audit_details = (
            await db.execute(
                text("SELECT details FROM audit_logs WHERE tenant_id = :t"),
                {"t": tenant},
            )
        ).scalar_one()
        raw_audit_str = raw_audit_details if isinstance(raw_audit_details, str) else json.dumps(raw_audit_details)
        assert "_enc" in raw_audit_str
        assert secret_payload not in raw_audit_str

        raw_tool_row = (
            await db.execute(
                text("SELECT input_parameters, raw_result, error_message FROM tool_executions WHERE id = 'tool_enc_01'")
            )
        ).one()
        for col_val in raw_tool_row:
            col_str = col_val if isinstance(col_val, str) else json.dumps(col_val)
            assert secret_payload not in col_str
            assert secret_error not in col_str

        # Without the right key, decryption fails
        wrong_key = Fernet.generate_key()
        with pytest.raises(ValueError, match="Unable to decrypt"):
            decrypt_str(encrypt_str(secret_error), key=wrong_key)

        monkeypatch.setenv("LOG_ENCRYPTION_KEY", wrong_key.decode())
        tampered_read = (
            await db.execute(select(AuditLog).where(AuditLog.tenant_id == tenant))
        ).scalar_one()
        assert tampered_read.details == {"_encrypted": True, "error": "decryption_failed"}

        # Restore valid key -> transparent decryption works
        monkeypatch.setenv("LOG_ENCRYPTION_KEY", env_key)
        db.expire_all()
        valid_read = (
            await db.execute(select(AuditLog).where(AuditLog.tenant_id == tenant))
        ).scalar_one()
        assert valid_read.details == {"request_secret": secret_payload}
        break

    # Key must be absent from repository files
    repo_root = pathlib.Path(__file__).resolve().parents[2]
    for cfg_path in (repo_root / ".env.example", repo_root / "backend" / ".env.example"):
        content = cfg_path.read_text(encoding="utf-8")
        assert env_key not in content
        assert "LOG_ENCRYPTION_KEY=\n" in content or content.rstrip().endswith("LOG_ENCRYPTION_KEY=")


@pytest.mark.asyncio
async def test_log_retention_default_90_days_and_audited_purge(client: AsyncClient) -> None:
    from app.core.database import get_db
    from app.main import app

    assert settings.LOG_RETENTION_DAYS == 90

    tenant = "tenant_retention_01"
    now = datetime.now(UTC)
    async for db in app.dependency_overrides[get_db]():
        db.add(Tenant(id=tenant, name="Retention Tenant", slug="ret-tenant", business_mode="hybrid"))
        await db.flush()
        db.add_all(
            [
                ToolExecution(
                    id="tool_old_91d",
                    tenant_id=tenant,
                    tool_name="get_balances",
                    caller_agent="accounts_agent",
                    caller_id="cust_01",
                    status="success",
                    input_parameters={"note": "old"},
                    duration_ms=3.0,
                    created_at=now - timedelta(days=91),
                ),
                ToolExecution(
                    id="tool_fresh_1d",
                    tenant_id=tenant,
                    tool_name="get_balances",
                    caller_agent="accounts_agent",
                    caller_id="cust_01",
                    status="success",
                    input_parameters={"note": "fresh"},
                    duration_ms=2.0,
                    created_at=now - timedelta(days=1),
                ),
            ]
        )
        await db.commit()
        break

    admin_headers = _auth("admin_ret_01", "admin", tenant)
    stepup = await client.post("/api/v1/admin/logs/step-up", headers={**admin_headers, "X-MFA-Code": "123456"})
    assert stepup.status_code == 200
    stepup_headers = {**admin_headers, "X-Logs-Stepup-Token": stepup.json()["data"]["stepup_token"]}

    purge_res = await client.post("/api/v1/admin/logs/purge", headers=stepup_headers)
    assert purge_res.status_code == 200
    purge_data = purge_res.json()["data"]
    assert purge_data["retention_days"] == 90
    assert purge_data["purged_tool_executions"] == 1

    async for db in app.dependency_overrides[get_db]():
        remaining = (
            await db.execute(select(ToolExecution).where(ToolExecution.tenant_id == tenant))
        ).scalars().all()
        assert [r.id for r in remaining] == ["tool_fresh_1d"]

        purge_audits = (
            await db.execute(
                select(AuditLog).where(
                    AuditLog.tenant_id == tenant,
                    AuditLog.event_type == "LOG_RETENTION_PURGE",
                )
            )
        ).scalars().all()
        assert len(purge_audits) == 1
        assert purge_audits[0].details is not None
        assert purge_audits[0].details["purged_tool_executions"] == 1
        break

    verify_res = await client.get("/api/v1/audit/verify", headers=admin_headers)
    assert verify_res.status_code == 200
    assert verify_res.json()["data"]["valid"] is True


@pytest.mark.asyncio
async def test_startup_refuses_production_without_log_key_and_warns_in_development(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from app.core import log_crypto
    from app.main import lifespan
    from scripts import check_env

    monkeypatch.delenv("LOG_ENCRYPTION_KEY", raising=False)
    monkeypatch.setattr(settings, "LOG_ENCRYPTION_KEY", None)
    monkeypatch.setattr(log_crypto, "_PROCESS_EPHEMERAL_KEY", None)

    # 1. Production with no LOG_ENCRYPTION_KEY fails to start
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("DATABASE_URL", "sqlite+aiosqlite:///./local.db")
    monkeypatch.setenv("SECRET_KEY", "prod-test-secret-key-at-least-32-chars")
    monkeypatch.setenv("ALLOW_DEV_STATIC_JWT_SECRET", "false")

    from app.main import app

    with pytest.raises(RuntimeError, match="LOG_ENCRYPTION_KEY must be set"):
        async with lifespan(app):
            pass

    errors = check_env.validate_env()
    assert any("LOG_ENCRYPTION_KEY must be set when APP_ENV=production" in e for e in errors)

    # 2. Staging (non-development) with no LOG_ENCRYPTION_KEY also fails
    monkeypatch.setenv("APP_ENV", "staging")
    with pytest.raises(RuntimeError, match="LOG_ENCRYPTION_KEY must be set"):
        log_crypto.get_log_encryption_key()

    # 3. Development with no key starts and logs a warning
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setattr(log_crypto, "_PROCESS_EPHEMERAL_KEY", None)
    capsys.readouterr()

    async with lifespan(app):
        pass

    captured_out = capsys.readouterr().out
    assert "LOG_ENCRYPTION_KEY is not set in development" in captured_out
    assert '"level": "WARNING"' in captured_out or "WARNING" in captured_out
    assert check_env.validate_env() == []

    # 4. Production WITH LOG_ENCRYPTION_KEY set succeeds
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("LOG_ENCRYPTION_KEY", Fernet.generate_key().decode())
    assert check_env.validate_env() == []
    async with lifespan(app):
        pass
