"""Admin settings console Phase 4: encrypted database backup + temporary DB restore verification."""

import hashlib
import json
import os
import sqlite3
import tempfile
import uuid
import zlib
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from cryptography.fernet import Fernet, InvalidToken
from pydantic import BaseModel
from sqlalchemy import DateTime, create_engine, event, func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthenticatedUser
from app.core.config import settings
from app.core.database import Base
from app.core.log_crypto import get_log_encryption_key
from app.models.admin_settings import (
    AdminGeneratedReport,
    AdminSetting,
    AdminSettingChange,
    AdminUserChangeRequest,
)
from app.models.backup import BackupRecord, RestoreDrill
from app.models.banking import (
    BankAccount,
    BankCard,
    BankTransaction,
    BankTransfer,
    PolicyDocument,
    RiskAlert,
)
from app.models.conversation import Conversation, Message
from app.models.customer import Customer
from app.models.enterprise import AuditLog
from app.models.tenant import OrganizationSettings, Tenant
from app.models.tool import ToolExecution
from app.models.user import User
from app.services.banking.service import BankingService, ValidationRuleError
from app.services.infrastructure.admin_logs import PaginatedResult

# Ordered cleanly by foreign-key dependencies so temp DB restore validates FK integrity.
_SNAPSHOT_MODELS: tuple[type[Any], ...] = (
    Tenant,
    OrganizationSettings,
    User,
    Customer,
    BankAccount,
    BankTransaction,
    BankTransfer,
    BankCard,
    RiskAlert,
    PolicyDocument,
    Conversation,
    Message,
    AdminSetting,
    AdminSettingChange,
    AdminUserChangeRequest,
    AdminGeneratedReport,
    AuditLog,
    ToolExecution,
)

_BACKEND_ROOT = Path(__file__).resolve().parents[3]


class BackupTargetInfo(BaseModel):
    name: str
    description: str
    encryption_required: bool = True


class AdminBackupItem(BaseModel):
    id: str
    target_name: str
    status: str
    restore_status: str
    is_encrypted: bool
    encryption_algorithm: str
    size_bytes: int
    sha256_checksum: str
    tables_validated: int
    records_validated: int
    checksum_verified: bool
    drill_notes: str | None = None
    created_by_user_id: str | None = None
    expires_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime


@dataclass(frozen=True)
class RestoreVerificationResult:
    tables_validated: int
    records_validated: int
    checksum_verified: bool
    rto_seconds: int
    notes: str


def _resolve_backup_target_dir(target_name: str) -> Path:
    configured = settings.BACKUP_TARGETS.get(target_name)
    if not configured:
        allowed = ", ".join(sorted(settings.BACKUP_TARGETS.keys()))
        raise ValidationRuleError(
            f"Invalid backup target '{target_name}'. Allowed configured targets: {allowed}."
        )
    raw_path = Path(configured)
    base_dir = raw_path if raw_path.is_absolute() else (_BACKEND_ROOT / raw_path)
    resolved_dir = base_dir.resolve()
    resolved_dir.mkdir(parents=True, exist_ok=True)
    return resolved_dir


def _serialize_row(model_cls: type[Any], row: Any) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for col in model_cls.__table__.columns:
        val = getattr(row, col.name)
        if isinstance(val, datetime):
            out[col.name] = val.isoformat()
        else:
            out[col.name] = val
    return out


def _deserialize_row(model_cls: type[Any], raw_row: dict[str, Any]) -> dict[str, Any]:
    parsed: dict[str, Any] = {}
    for col in model_cls.__table__.columns:
        if col.name not in raw_row:
            continue
        val = raw_row[col.name]
        if val is not None and isinstance(col.type, DateTime) and isinstance(val, str):
            dt = datetime.fromisoformat(val)
            parsed[col.name] = dt if dt.tzinfo else dt.replace(tzinfo=UTC)
        else:
            parsed[col.name] = val
    return parsed


def _to_backup_item(record: BackupRecord, drill: RestoreDrill | None) -> AdminBackupItem:
    meta = record.meta_data if isinstance(record.meta_data, dict) else {}
    target_name = str(meta.get("target_name") or record.target_type)
    restore_status = (
        drill.status
        if drill is not None
        else str(meta.get("restore_status") or ("SUCCESS" if record.status == "COMPLETED" else "FAILED"))
    )
    return AdminBackupItem(
        id=record.id,
        target_name=target_name,
        status=record.status,
        restore_status=restore_status,
        is_encrypted=record.is_encrypted,
        encryption_algorithm=record.encryption_algorithm,
        size_bytes=record.size_bytes,
        sha256_checksum=record.sha256_checksum,
        tables_validated=drill.tables_validated if drill else int(meta.get("tables_validated", 0)),
        records_validated=drill.records_validated if drill else int(meta.get("records_validated", 0)),
        checksum_verified=drill.checksum_verified if drill else False,
        drill_notes=drill.drill_notes if drill else None,
        created_by_user_id=str(meta.get("actor_id")) if meta.get("actor_id") else None,
        expires_at=record.expires_at,
        completed_at=record.completed_at,
        created_at=record.created_at,
    )


class AdminSettingsBackupService:
    """Encrypted database backup and mandatory temporary-database restore verification."""

    @classmethod
    def list_targets(cls) -> list[BackupTargetInfo]:
        return [
            BackupTargetInfo(
                name=name,
                description=f"Configured encrypted backup repository ({name})",
                encryption_required=True,
            )
            for name in sorted(settings.BACKUP_TARGETS.keys())
        ]

    @classmethod
    async def _get_backup_retention_days(cls, db: AsyncSession, tenant_id: str) -> int:
        row = (
            await db.execute(
                select(AdminSetting).where(
                    AdminSetting.tenant_id == tenant_id,
                    AdminSetting.section == "backup",
                    AdminSetting.setting_key == "backup_retention_days",
                )
            )
        ).scalar_one_or_none()
        if row and isinstance(row.value_json, dict):
            val = row.value_json.get("value")
            if isinstance(val, int) and not isinstance(val, bool) and 7 <= val <= 3650:
                return val
        return 90

    @classmethod
    async def list_backups(
        cls,
        db: AsyncSession,
        user: AuthenticatedUser,
        *,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResult[AdminBackupItem]:
        filters = [BackupRecord.tenant_id == user.tenant_id]
        total = int((await db.execute(select(func.count(BackupRecord.id)).where(*filters))).scalar() or 0)
        records = (
            await db.execute(
                select(BackupRecord)
                .where(*filters)
                .order_by(BackupRecord.created_at.desc(), BackupRecord.id.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        ).scalars().all()

        backup_ids = [r.id for r in records]
        drills_by_backup: dict[str, RestoreDrill] = {}
        if backup_ids:
            drill_rows = (
                await db.execute(
                    select(RestoreDrill)
                    .where(
                        RestoreDrill.tenant_id == user.tenant_id,
                        RestoreDrill.backup_id.in_(backup_ids),
                    )
                    .order_by(RestoreDrill.created_at.desc())
                )
            ).scalars().all()
            for dr in drill_rows:
                drills_by_backup.setdefault(dr.backup_id, dr)

        await BankingService.record_audit(
            db,
            user,
            event_type="ADMIN_SETTINGS_BACKUP_VIEW",
            target_resource="admin:settings:backup",
            status="SUCCESS",
            details={"page": page, "row_count": len(records), "viewed_at": datetime.now(UTC).isoformat()},
        )
        await db.commit()

        return PaginatedResult[AdminBackupItem](
            items=[_to_backup_item(r, drills_by_backup.get(r.id)) for r in records],
            total=total,
            page=page,
            page_size=page_size,
        )

    @classmethod
    async def _collect_snapshot_payload(
        cls,
        db: AsyncSession,
        *,
        tenant_id: str,
        backup_id: str,
    ) -> tuple[bytes, str, dict[str, int]]:
        tables_data: dict[str, list[dict[str, Any]]] = {}
        row_counts: dict[str, int] = {}
        for model_cls in _SNAPSHOT_MODELS:
            tbl_name = model_cls.__tablename__
            if model_cls is Tenant:
                stmt = select(model_cls).where(model_cls.id == tenant_id)
            else:
                stmt = select(model_cls).where(model_cls.tenant_id == tenant_id)
            rows = (await db.execute(stmt)).scalars().all()
            serialized = [_serialize_row(model_cls, r) for r in rows]
            tables_data[tbl_name] = serialized
            row_counts[tbl_name] = len(serialized)

        snapshot_obj = {
            "backup_id": backup_id,
            "tenant_id": tenant_id,
            "created_at": datetime.now(UTC).isoformat(),
            "row_counts": row_counts,
            "tables": tables_data,
        }
        plaintext_bytes = json.dumps(snapshot_obj, separators=(",", ":"), sort_keys=True, default=str).encode("utf-8")
        checksum = hashlib.sha256(plaintext_bytes).hexdigest()
        return plaintext_bytes, checksum, row_counts

    @classmethod
    def _verify_restore_in_temp_db(
        cls,
        *,
        snapshot_file: Path,
        expected_checksum: str,
        key: bytes,
    ) -> RestoreVerificationResult:
        started_at = datetime.now(UTC)
        try:
            encrypted_blob = snapshot_file.read_bytes()
            decrypted_compressed = Fernet(key).decrypt(encrypted_blob)
            plaintext_bytes = zlib.decompress(decrypted_compressed)
        except (OSError, InvalidToken, zlib.error) as exc:
            raise RuntimeError(f"Encrypted snapshot decryption/decompression failed: {exc}") from exc

        actual_checksum = hashlib.sha256(plaintext_bytes).hexdigest()
        if actual_checksum != expected_checksum:
            raise RuntimeError("Snapshot SHA-256 checksum verification failed during restore test.")

        payload = json.loads(plaintext_bytes.decode("utf-8"))
        tables_data = payload.get("tables", {})
        expected_counts = payload.get("row_counts", {})
        if not isinstance(tables_data, dict) or not isinstance(expected_counts, dict):
            raise TypeError("Invalid snapshot structure during restore verification.")

        model_by_table = {m.__tablename__: m for m in _SNAPSHOT_MODELS}
        total_records = 0
        validated_tables = 0

        with tempfile.TemporaryDirectory(prefix="bank_restore_test_") as tmp_dir:
            tmp_db_path = Path(tmp_dir) / "restore_verify.db"
            engine = create_engine(f"sqlite:///{tmp_db_path}")

            @event.listens_for(engine, "connect")
            def _enable_sqlite_fks(dbapi_conn: sqlite3.Connection, _conn_record: Any) -> None:
                cursor = dbapi_conn.cursor()
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.close()

            try:
                Base.metadata.create_all(engine)
                with engine.begin() as conn:
                    for model_cls in _SNAPSHOT_MODELS:
                        tbl_name = model_cls.__tablename__
                        raw_rows = tables_data.get(tbl_name, [])
                        if not isinstance(raw_rows, list):
                            raise TypeError(f"Corrupt rows list for table '{tbl_name}'.")
                        if raw_rows:
                            deserialized = [_deserialize_row(model_cls, r) for r in raw_rows]
                            conn.execute(model_by_table[tbl_name].__table__.insert(), deserialized)

                    for model_cls in _SNAPSHOT_MODELS:
                        tbl_name = model_cls.__tablename__
                        restored_count = int(
                            conn.execute(text(f"SELECT COUNT(*) FROM {tbl_name}")).scalar() or 0
                        )
                        expected_count = int(expected_counts.get(tbl_name, 0))
                        if restored_count != expected_count:
                            raise RuntimeError(
                                f"Restore count mismatch on '{tbl_name}': expected {expected_count}, got {restored_count}."
                            )
                        validated_tables += 1
                        total_records += restored_count
            finally:
                engine.dispose()

        elapsed = max(1, int((datetime.now(UTC) - started_at).total_seconds()))
        return RestoreVerificationResult(
            tables_validated=validated_tables,
            records_validated=total_records,
            checksum_verified=True,
            rto_seconds=elapsed,
            notes=f"Encrypted snapshot decrypted and verified across {validated_tables} tables ({total_records} rows) in temporary SQLite DB.",
        )

    @classmethod
    async def run_backup_with_restore_test(
        cls,
        db: AsyncSession,
        user: AuthenticatedUser,
        *,
        target_name: str,
        encrypt: bool = True,
        notes: str | None = None,
    ) -> AdminBackupItem:
        if not encrypt:
            await BankingService.record_audit(
                db,
                user,
                event_type="ADMIN_SETTINGS_UNENCRYPTED_BACKUP_REFUSED",
                target_resource=f"admin:settings:backup:{target_name}",
                status="DENIED",
                details={"reason": "UNENCRYPTED_BACKUP_FORBIDDEN", "target_name": target_name},
            )
            await db.commit()
            raise ValidationRuleError("Unencrypted backups are refused; encryption at rest is mandatory.")

        target_dir = _resolve_backup_target_dir(target_name)
        key = get_log_encryption_key()
        retention_days = await cls._get_backup_retention_days(db, user.tenant_id)
        now = datetime.now(UTC)
        backup_id = str(uuid.uuid4())
        stamp = now.strftime("%Y%m%dT%H%M%SZ")
        safe_tenant = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in user.tenant_id)
        filename = f"backup_{safe_tenant}_{stamp}_{backup_id[:8]}.bak.enc"
        snapshot_path = (target_dir / filename).resolve()
        if os.path.commonpath([str(target_dir), str(snapshot_path)]) != str(target_dir):
            raise ValidationRuleError("Resolved snapshot path escaped configured target directory.")

        plaintext_bytes, checksum, row_counts = await cls._collect_snapshot_payload(
            db,
            tenant_id=user.tenant_id,
            backup_id=backup_id,
        )
        compressed = zlib.compress(plaintext_bytes, level=6)
        encrypted_blob = Fernet(key).encrypt(compressed)
        snapshot_path.write_bytes(encrypted_blob)

        storage_label = f"target:{target_name}/{filename}"
        record = BackupRecord(
            id=backup_id,
            tenant_id=user.tenant_id,
            backup_type="FULL",
            target_type=target_name,
            status="IN_PROGRESS",
            storage_path=storage_label,
            size_bytes=len(encrypted_blob),
            sha256_checksum=checksum,
            is_encrypted=True,
            encryption_algorithm="FERNET-AES128-CBC-HMAC",
            retention_tier="MANUAL",
            expires_at=now + timedelta(days=retention_days),
            completed_at=None,
            meta_data={
                "target_name": target_name,
                "retention_days": retention_days,
                "actor_id": user.user_id,
                "notes": notes.strip() if notes and notes.strip() else None,
                "table_row_counts": row_counts,
            },
        )
        db.add(record)
        await db.flush()

        drill: RestoreDrill
        try:
            verify_res = cls._verify_restore_in_temp_db(
                snapshot_file=snapshot_path,
                expected_checksum=checksum,
                key=key,
            )
            record.status = "COMPLETED"
            record.completed_at = datetime.now(UTC)
            record.meta_data = {
                **(record.meta_data or {}),
                "restore_status": "SUCCESS",
                "tables_validated": verify_res.tables_validated,
                "records_validated": verify_res.records_validated,
            }
            drill = RestoreDrill(
                id=str(uuid.uuid4()),
                backup_id=record.id,
                tenant_id=user.tenant_id,
                status="SUCCESS",
                rto_seconds=verify_res.rto_seconds,
                rpo_minutes=0,
                tables_validated=verify_res.tables_validated,
                records_validated=verify_res.records_validated,
                checksum_verified=verify_res.checksum_verified,
                drill_notes=verify_res.notes,
                executed_by=user.user_id,
            )
            db.add(drill)

            await BankingService.record_audit(
                db,
                user,
                event_type="ADMIN_SETTINGS_BACKUP_CREATED",
                target_resource=f"admin:settings:backup:{record.id}",
                status="SUCCESS",
                details={
                    "backup_id": record.id,
                    "target_name": target_name,
                    "is_encrypted": True,
                    "size_bytes": record.size_bytes,
                    "sha256_checksum": checksum,
                    "created_at": now.isoformat(),
                },
            )
            await BankingService.record_audit(
                db,
                user,
                event_type="ADMIN_SETTINGS_BACKUP_RESTORE_TEST",
                target_resource=f"admin:settings:backup:{record.id}:restore",
                status="SUCCESS",
                details={
                    "backup_id": record.id,
                    "drill_id": drill.id,
                    "target_name": target_name,
                    "tables_validated": verify_res.tables_validated,
                    "records_validated": verify_res.records_validated,
                    "checksum_verified": verify_res.checksum_verified,
                    "verified_at": datetime.now(UTC).isoformat(),
                },
            )
        except (RuntimeError, ValueError, TypeError, OSError, SQLAlchemyError) as exc:
            err_msg = str(exc)
            record.status = "FAILED"
            record.completed_at = datetime.now(UTC)
            record.meta_data = {
                **(record.meta_data or {}),
                "restore_status": "FAILED",
                "restore_error": err_msg,
            }
            drill = RestoreDrill(
                id=str(uuid.uuid4()),
                backup_id=record.id,
                tenant_id=user.tenant_id,
                status="FAILED",
                rto_seconds=0,
                rpo_minutes=0,
                tables_validated=0,
                records_validated=0,
                checksum_verified=False,
                drill_notes=f"Restore verification failed: {err_msg}",
                executed_by=user.user_id,
            )
            db.add(drill)

            await BankingService.record_audit(
                db,
                user,
                event_type="ADMIN_SETTINGS_BACKUP_FAILED",
                target_resource=f"admin:settings:backup:{record.id}",
                status="FAILED",
                details={
                    "backup_id": record.id,
                    "target_name": target_name,
                    "error": err_msg,
                    "failed_at": datetime.now(UTC).isoformat(),
                },
            )
            await BankingService.record_audit(
                db,
                user,
                event_type="ADMIN_SETTINGS_BACKUP_RESTORE_TEST",
                target_resource=f"admin:settings:backup:{record.id}:restore",
                status="FAILED",
                details={
                    "backup_id": record.id,
                    "drill_id": drill.id,
                    "target_name": target_name,
                    "error": err_msg,
                    "failed_at": datetime.now(UTC).isoformat(),
                },
            )

        await db.commit()
        await db.refresh(record)
        await db.refresh(drill)
        return _to_backup_item(record, drill)
