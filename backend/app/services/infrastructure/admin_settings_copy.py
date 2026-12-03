"""Admin settings console Phase 5: allow-listed encrypted copy of database & logs (live move refused)."""

import hashlib
import json
import os
import uuid
import zlib
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from cryptography.fernet import Fernet
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthenticatedUser
from app.core.config import settings
from app.core.log_crypto import get_log_encryption_key
from app.models.admin_settings import AdminDataCopyRecord
from app.models.enterprise import AuditLog
from app.models.tool import ToolExecution
from app.services.banking.service import BankingService, ConflictRuleError, ValidationRuleError
from app.services.infrastructure.admin_logs import (
    PaginatedResult,
    _load_known_customer_names,
    _redact_obj,
    _redact_text,
)
from app.services.infrastructure.admin_settings_backup import AdminSettingsBackupService
from app.services.privacy.redaction import RedactionService

CopyResourceType = Literal["database", "logs"]
CopyActionType = Literal["copy", "move"]

_BACKEND_ROOT = Path(__file__).resolve().parents[3]


class CopyTargetInfo(BaseModel):
    name: str
    resource_type: str
    description: str
    encrypted_required: bool = True


class AdminDataCopyItem(BaseModel):
    id: str
    resource_type: str
    action: str
    target_name: str
    status: str
    is_encrypted: bool
    size_bytes: int
    sha256_checksum: str
    row_count: int
    requested_by_user_id: str
    created_at: datetime


def _get_targets_map(resource_type: str) -> dict[str, str]:
    if resource_type == "database":
        return settings.DATABASE_COPY_TARGETS
    if resource_type == "logs":
        return settings.LOG_COPY_TARGETS
    raise ValidationRuleError(f"Unsupported resource_type '{resource_type}'.")


def _to_copy_item(row: AdminDataCopyRecord) -> AdminDataCopyItem:
    return AdminDataCopyItem(
        id=row.id,
        resource_type=row.resource_type,
        action=row.action,
        target_name=row.target_name,
        status=row.status,
        is_encrypted=row.is_encrypted,
        size_bytes=row.size_bytes,
        sha256_checksum=row.sha256_checksum,
        row_count=row.row_count,
        requested_by_user_id=row.requested_by_user_id,
        created_at=row.created_at,
    )


class AdminSettingsCopyService:
    """Allow-listed encrypted copies for database snapshots & logs; refuses live DB move."""

    @classmethod
    def list_targets(cls, resource_type: str | None = None) -> list[CopyTargetInfo]:
        types_to_list = (
            [resource_type] if resource_type in ("database", "logs") else ["database", "logs"]
        )
        if resource_type is not None and resource_type not in ("database", "logs"):
            raise ValidationRuleError(f"Unsupported resource_type '{resource_type}'.")
        items: list[CopyTargetInfo] = []
        for rtype in types_to_list:
            mapping = _get_targets_map(rtype)
            for name in sorted(mapping.keys()):
                items.append(
                    CopyTargetInfo(
                        name=name,
                        resource_type=rtype,
                        description=f"Configured encrypted {rtype} copy target ({name})",
                        encrypted_required=True,
                    )
                )
        return items

    @classmethod
    async def list_copy_history(
        cls,
        db: AsyncSession,
        user: AuthenticatedUser,
        *,
        resource_type: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResult[AdminDataCopyItem]:
        if resource_type is not None and resource_type not in ("database", "logs"):
            raise ValidationRuleError(f"Unsupported resource_type '{resource_type}'.")

        filters: list[Any] = [AdminDataCopyRecord.tenant_id == user.tenant_id]
        if resource_type:
            filters.append(AdminDataCopyRecord.resource_type == resource_type)

        total = int(
            (await db.execute(select(func.count(AdminDataCopyRecord.id)).where(*filters))).scalar() or 0
        )
        rows = (
            await db.execute(
                select(AdminDataCopyRecord)
                .where(*filters)
                .order_by(AdminDataCopyRecord.created_at.desc(), AdminDataCopyRecord.id.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        ).scalars().all()

        await BankingService.record_audit(
            db,
            user,
            event_type="ADMIN_SETTINGS_COPY_HISTORY_VIEW",
            target_resource=f"admin:settings:copy:{resource_type or 'all'}",
            status="SUCCESS",
            details={"resource_type": resource_type or "all", "page": page, "viewed_at": datetime.now(UTC).isoformat()},
        )
        await db.commit()

        return PaginatedResult[AdminDataCopyItem](
            items=[_to_copy_item(r) for r in rows],
            total=total,
            page=page,
            page_size=page_size,
        )

    @classmethod
    async def _resolve_allowlisted_dir(
        cls,
        db: AsyncSession,
        user: AuthenticatedUser,
        *,
        resource_type: str,
        target_name: str,
        destination_path: str | None,
    ) -> Path:
        if destination_path is not None and destination_path.strip():
            await BankingService.record_audit(
                db,
                user,
                event_type="ADMIN_SETTINGS_COPY_TARGET_DENIED",
                target_resource=f"admin:settings:copy:{resource_type}",
                status="DENIED",
                details={"reason": "FREE_TYPED_PATH_FORBIDDEN", "target_name": target_name},
            )
            await db.commit()
            raise ValidationRuleError("Free-typed paths are forbidden; choose a configured named target.")

        mapping = _get_targets_map(resource_type)
        # Reject path traversal characters or unregistered target names
        if (
            not target_name
            or "/" in target_name
            or "\\" in target_name
            or ".." in target_name
            or target_name not in mapping
        ):
            await BankingService.record_audit(
                db,
                user,
                event_type="ADMIN_SETTINGS_COPY_TARGET_DENIED",
                target_resource=f"admin:settings:copy:{resource_type}:{target_name}",
                status="DENIED",
                details={"reason": "TARGET_OUTSIDE_ALLOWLIST", "target_name": target_name},
            )
            await db.commit()
            allowed = ", ".join(sorted(mapping.keys()))
            raise ValidationRuleError(
                f"Target '{target_name}' is outside configured allow-list. Allowed: {allowed}."
            )

        configured_path = mapping[target_name]
        raw_path = Path(configured_path)
        resolved = (raw_path if raw_path.is_absolute() else (_BACKEND_ROOT / raw_path)).resolve()
        resolved.mkdir(parents=True, exist_ok=True)
        return resolved

    @classmethod
    async def _collect_redacted_logs_payload(
        cls,
        db: AsyncSession,
        user: AuthenticatedUser,
        copy_id: str,
    ) -> tuple[bytes, str, int]:
        known_names = await _load_known_customer_names(db, user.tenant_id)
        redactor = RedactionService()
        session_id = f"log_copy_{copy_id}"

        audit_rows = (
            await db.execute(
                select(AuditLog)
                .where(AuditLog.tenant_id == user.tenant_id)
                .order_by(AuditLog.chain_seq.asc(), AuditLog.created_at.asc())
            )
        ).scalars().all()
        tool_rows = (
            await db.execute(
                select(ToolExecution)
                .where(ToolExecution.tenant_id == user.tenant_id)
                .order_by(ToolExecution.created_at.asc())
            )
        ).scalars().all()

        sanitized_audits = [
            {
                "id": row.id,
                "chain_seq": row.chain_seq,
                "actor_id": row.actor_id,
                "actor_role": row.actor_role,
                "event_type": row.event_type,
                "target_resource": _redact_text(
                    row.target_resource,
                    redactor=redactor,
                    tenant_id=user.tenant_id,
                    session_id=session_id,
                    user_id=user.user_id,
                    known_names=known_names,
                ),
                "status": row.status,
                "details": _redact_obj(
                    row.details,
                    redactor=redactor,
                    tenant_id=user.tenant_id,
                    session_id=session_id,
                    user_id=user.user_id,
                    known_names=known_names,
                ),
                "event_hash": row.event_hash,
                "created_at": row.created_at.isoformat(),
            }
            for row in audit_rows
        ]
        sanitized_tools = [
            {
                "id": row.id,
                "tool_name": row.tool_name,
                "caller_agent": row.caller_agent,
                "actor_id": row.requested_by_user_id or row.caller_id,
                "status": row.status,
                "duration_ms": row.duration_ms,
                "error_summary": _redact_text(
                    row.error_message,
                    redactor=redactor,
                    tenant_id=user.tenant_id,
                    session_id=session_id,
                    user_id=user.user_id,
                    known_names=known_names,
                )
                if row.error_message
                else None,
                "created_at": row.created_at.isoformat(),
            }
            for row in tool_rows
        ]

        row_count = len(sanitized_audits) + len(sanitized_tools)
        payload = {
            "copy_id": copy_id,
            "tenant_id": user.tenant_id,
            "exported_at": datetime.now(UTC).isoformat(),
            "audit_logs": sanitized_audits,
            "tool_executions": sanitized_tools,
        }
        plaintext = json.dumps(payload, separators=(",", ":"), sort_keys=True, default=str).encode("utf-8")
        checksum = hashlib.sha256(plaintext).hexdigest()
        return plaintext, checksum, row_count

    @classmethod
    async def execute_copy_or_move(
        cls,
        db: AsyncSession,
        user: AuthenticatedUser,
        *,
        resource_type: str,
        action: str,
        target_name: str,
        destination_path: str | None = None,
    ) -> AdminDataCopyItem:
        if resource_type not in ("database", "logs"):
            raise ValidationRuleError(f"Unsupported resource_type '{resource_type}'.")
        if action not in ("copy", "move"):
            raise ValidationRuleError("action must be 'copy' or 'move'.")

        # Live database move is strictly forbidden; logs cannot be moved either.
        if action == "move":
            event = (
                "ADMIN_SETTINGS_LIVE_DB_MOVE_REFUSED"
                if resource_type == "database"
                else "ADMIN_SETTINGS_LOG_MOVE_REFUSED"
            )
            await BankingService.record_audit(
                db,
                user,
                event_type=event,
                target_resource=f"admin:settings:copy:{resource_type}:{target_name}",
                status="DENIED",
                details={
                    "reason": "LIVE_DATABASE_MOVE_FORBIDDEN",
                    "resource_type": resource_type,
                    "target_name": target_name,
                    "runbook": "docs/RUNBOOK.md",
                },
            )
            await db.commit()
            raise ConflictRuleError(
                "Moving the live database (or immutable logs) is refused. Follow the backup-then-restore procedure in docs/RUNBOOK.md."
            )

        target_dir = await cls._resolve_allowlisted_dir(
            db,
            user,
            resource_type=resource_type,
            target_name=target_name,
            destination_path=destination_path,
        )

        key = get_log_encryption_key()
        now = datetime.now(UTC)
        copy_id = str(uuid.uuid4())
        stamp = now.strftime("%Y%m%dT%H%M%SZ")
        safe_tenant = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in user.tenant_id)
        ext = "dbcopy.enc" if resource_type == "database" else "logcopy.enc"
        filename = f"{resource_type}_{safe_tenant}_{stamp}_{copy_id[:8]}.{ext}"
        dest_file = (target_dir / filename).resolve()
        if os.path.commonpath([str(target_dir), str(dest_file)]) != str(target_dir):
            raise ValidationRuleError("Resolved destination path escaped allow-listed directory.")

        if resource_type == "database":
            plaintext, checksum, row_counts = await AdminSettingsBackupService._collect_snapshot_payload(
                db,
                tenant_id=user.tenant_id,
                backup_id=copy_id,
            )
            row_count = sum(row_counts.values())
            audit_event = "ADMIN_SETTINGS_DATABASE_COPIED"
        else:
            plaintext, checksum, row_count = await cls._collect_redacted_logs_payload(
                db,
                user,
                copy_id=copy_id,
            )
            audit_event = "ADMIN_SETTINGS_LOGS_COPIED"

        encrypted_blob = Fernet(key).encrypt(zlib.compress(plaintext, level=6))
        dest_file.write_bytes(encrypted_blob)

        rec = AdminDataCopyRecord(
            id=copy_id,
            tenant_id=user.tenant_id,
            resource_type=resource_type,
            action="copy",
            target_name=target_name,
            storage_label=f"target:{target_name}/{filename}",
            status="COMPLETED",
            is_encrypted=True,
            size_bytes=len(encrypted_blob),
            sha256_checksum=checksum,
            row_count=row_count,
            requested_by_user_id=user.user_id,
        )
        db.add(rec)
        await db.flush()

        await BankingService.record_audit(
            db,
            user,
            event_type=audit_event,
            target_resource=f"admin:settings:copy:{resource_type}:{target_name}",
            status="SUCCESS",
            details={
                "copy_id": copy_id,
                "resource_type": resource_type,
                "target_name": target_name,
                "is_encrypted": True,
                "size_bytes": len(encrypted_blob),
                "sha256_checksum": checksum,
                "row_count": row_count,
                "copied_at": now.isoformat(),
            },
        )
        await db.commit()
        await db.refresh(rec)
        return _to_copy_item(rec)
