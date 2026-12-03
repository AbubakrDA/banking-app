"""Admin settings console Phase 6: masked paginated log view (no raw download) & chat history metadata + separate step-up unmask."""

import base64
import hashlib
import hmac
import json
import time
import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException, status
from pydantic import BaseModel
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthenticatedUser
from app.core.config import settings
from app.core.mfa import get_mfa_provider
from app.models.admin_settings import AdminSetting
from app.models.conversation import Conversation, Message
from app.models.enterprise import AuditLog
from app.models.tool import ToolExecution
from app.services.banking.service import BankingService, ResourceNotFoundError, ValidationRuleError
from app.services.infrastructure.admin_logs import PaginatedResult
from app.services.infrastructure.admin_settings_reports import (
    _load_sensitive_literals,
    _scrub_report_text,
)
from app.services.privacy.redaction import RedactionService

_CHAT_UNMASK_SCOPE = "admin_chat_unmask"


class MaskedLogLineItem(BaseModel):
    line_number: int
    source: str
    level: str
    event: str
    actor_id: str
    actor_role: str
    status: str
    message_masked: str
    timestamp: datetime


class ChatHistoryMetadataItem(BaseModel):
    conversation_id: str
    customer_id: str
    channel: str
    status: str
    message_count: int
    flagged_count: int
    first_message_at: datetime | None = None
    last_message_at: datetime | None = None
    created_at: datetime


class ChatUnmaskStepUpResponse(BaseModel):
    chat_stepup_token: str
    stated_reason: str
    expires_in_seconds: int


class ChatUnmaskedMessageItem(BaseModel):
    id: str
    sender_type: str
    content: str
    is_flagged: bool
    created_at: datetime


class ChatUnmaskedConversationResponse(BaseModel):
    conversation_id: str
    channel: str
    status: str
    stated_reason: str
    viewed_by_user_id: str
    viewed_at: datetime
    messages: list[ChatUnmaskedMessageItem]


def issue_chat_unmask_token(
    user: AuthenticatedUser,
    *,
    ttl_seconds: int = 180,
    now_ts: int | None = None,
) -> str:
    """Issue a dedicated HMAC token scoped strictly to admin_chat_unmask (separate from logs step-up)."""
    issued_at = now_ts if now_ts is not None else int(time.time())
    payload = {
        "sub": user.user_id,
        "tenant_id": user.tenant_id,
        "role": user.role,
        "scope": _CHAT_UNMASK_SCOPE,
        "iat": issued_at,
        "exp": issued_at + ttl_seconds,
    }
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    b64_payload = base64.urlsafe_b64encode(raw).decode("utf-8").rstrip("=")
    sig = hmac.new(settings.SECRET_KEY.encode("utf-8"), b64_payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{b64_payload}.{sig}"


def verify_chat_unmask_token(
    token: str,
    user: AuthenticatedUser,
    *,
    now_ts: int | None = None,
) -> bool:
    if "." not in token:
        return False
    b64_payload, sig = token.split(".", 1)
    expected_sig = hmac.new(
        settings.SECRET_KEY.encode("utf-8"),
        b64_payload.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(sig, expected_sig):
        return False
    try:
        padding = "=" * (-len(b64_payload) % 4)
        payload = json.loads(base64.urlsafe_b64decode(b64_payload + padding).decode("utf-8"))
    except (ValueError, UnicodeDecodeError, json.JSONDecodeError):
        return False
    current = now_ts if now_ts is not None else int(time.time())
    return (
        payload.get("scope") == _CHAT_UNMASK_SCOPE
        and payload.get("sub") == user.user_id
        and payload.get("tenant_id") == user.tenant_id
        and payload.get("role") == "admin"
        and isinstance(payload.get("exp"), int)
        and current < payload["exp"]
    )


class AdminSettingsLogViewService:
    """Read-only, paginated, masked log stream view (no raw file download)."""

    @classmethod
    async def list_masked_log_entries(
        cls,
        db: AsyncSession,
        user: AuthenticatedUser,
        *,
        level: str | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResult[MaskedLogLineItem]:
        literals = await _load_sensitive_literals(db, user.tenant_id)
        redactor = RedactionService()
        session_id = f"log_view_{uuid.uuid4()}"

        audit_rows = (
            await db.execute(
                select(AuditLog)
                .where(AuditLog.tenant_id == user.tenant_id)
                .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
                .limit(200)
            )
        ).scalars().all()
        tool_rows = (
            await db.execute(
                select(ToolExecution)
                .where(ToolExecution.tenant_id == user.tenant_id)
                .order_by(ToolExecution.created_at.desc(), ToolExecution.id.desc())
                .limit(200)
            )
        ).scalars().all()

        combined: list[dict[str, Any]] = []
        for a in audit_rows:
            lvl = "WARNING" if a.status in ("DENIED", "FAILED") else "INFO"
            raw_msg = f"event={a.event_type} target={a.target_resource} status={a.status}"
            masked_msg = _scrub_report_text(
                raw_msg,
                redactor=redactor,
                tenant_id=user.tenant_id,
                user_id=user.user_id,
                literals=literals,
                session_id=session_id,
            )
            combined.append(
                {
                    "source": "audit_log",
                    "level": lvl,
                    "event": a.event_type,
                    "actor_id": a.actor_id,
                    "actor_role": a.actor_role,
                    "status": a.status,
                    "message_masked": masked_msg,
                    "timestamp": a.created_at,
                }
            )

        for t in tool_rows:
            lvl = "ERROR" if t.status == "failed" else "INFO"
            err_part = f" error={t.error_message}" if t.error_message else ""
            raw_msg = f"tool={t.tool_name} agent={t.caller_agent} status={t.status}{err_part}"
            masked_msg = _scrub_report_text(
                raw_msg,
                redactor=redactor,
                tenant_id=user.tenant_id,
                user_id=user.user_id,
                literals=literals,
                session_id=session_id,
            )
            combined.append(
                {
                    "source": "tool_execution",
                    "level": lvl,
                    "event": t.tool_name,
                    "actor_id": t.requested_by_user_id or t.caller_id,
                    "actor_role": t.requested_by_role or t.caller_agent,
                    "status": t.status,
                    "message_masked": masked_msg,
                    "timestamp": t.created_at,
                }
            )

        combined.sort(key=lambda item: item["timestamp"], reverse=True)

        if level and level.strip():
            norm_level = level.strip().upper()
            combined = [item for item in combined if item["level"] == norm_level]
        if search and search.strip():
            needle = search.strip().lower()
            combined = [
                item
                for item in combined
                if needle in str(item["event"]).lower() or needle in str(item["message_masked"]).lower()
            ]

        total = len(combined)
        offset = (page - 1) * page_size
        page_slice = combined[offset : offset + page_size]

        items = [
            MaskedLogLineItem(
                line_number=offset + idx + 1,
                source=str(entry["source"]),
                level=str(entry["level"]),
                event=str(entry["event"]),
                actor_id=str(entry["actor_id"]),
                actor_role=str(entry["actor_role"]),
                status=str(entry["status"]),
                message_masked=str(entry["message_masked"]),
                timestamp=entry["timestamp"],
            )
            for idx, entry in enumerate(page_slice)
        ]

        await BankingService.record_audit(
            db,
            user,
            event_type="ADMIN_SETTINGS_LOG_FILE_VIEW",
            target_resource="admin:settings:logs:view",
            status="SUCCESS",
            details={
                "level": level,
                "page": page,
                "page_size": page_size,
                "row_count": len(items),
                "viewed_at": datetime.now(UTC).isoformat(),
            },
        )
        await db.commit()

        return PaginatedResult[MaskedLogLineItem](
            items=items,
            total=total,
            page=page,
            page_size=page_size,
        )


class AdminSettingsChatHistoryService:
    """Chat history metadata by default; message text requires separate step-up + logged stated reason."""

    @classmethod
    async def _get_min_reason_length(cls, db: AsyncSession, tenant_id: str) -> int:
        row = (
            await db.execute(
                select(AdminSetting).where(
                    AdminSetting.tenant_id == tenant_id,
                    AdminSetting.section == "chat_history",
                    AdminSetting.setting_key == "chat_unmask_reason_min_length",
                )
            )
        ).scalar_one_or_none()
        if row and isinstance(row.value_json, dict):
            val = row.value_json.get("value")
            if isinstance(val, int) and not isinstance(val, bool) and 5 <= val <= 200:
                return val
        return 10

    @classmethod
    async def list_chat_metadata(
        cls,
        db: AsyncSession,
        user: AuthenticatedUser,
        *,
        channel: str | None = None,
        status_filter: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResult[ChatHistoryMetadataItem]:
        filters: list[Any] = [Conversation.tenant_id == user.tenant_id]
        if channel and channel.strip():
            filters.append(Conversation.channel == channel.strip())
        if status_filter and status_filter.strip():
            filters.append(Conversation.status == status_filter.strip())

        total = int((await db.execute(select(func.count(Conversation.id)).where(*filters))).scalar() or 0)

        flagged_sum = func.coalesce(
            func.sum(case((Message.is_flagged.is_(True), 1), else_=0)), 0
        )
        rows = (
            await db.execute(
                select(
                    Conversation.id,
                    Conversation.customer_id,
                    Conversation.channel,
                    Conversation.status,
                    Conversation.created_at,
                    func.count(Message.id).label("message_count"),
                    flagged_sum.label("flagged_count"),
                    func.min(Message.created_at).label("first_message_at"),
                    func.max(Message.created_at).label("last_message_at"),
                )
                .outerjoin(
                    Message,
                    (Message.conversation_id == Conversation.id)
                    & (Message.tenant_id == Conversation.tenant_id),
                )
                .where(*filters)
                .group_by(
                    Conversation.id,
                    Conversation.customer_id,
                    Conversation.channel,
                    Conversation.status,
                    Conversation.created_at,
                )
                .order_by(Conversation.created_at.desc(), Conversation.id.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        ).all()

        items = [
            ChatHistoryMetadataItem(
                conversation_id=r.id,
                customer_id=r.customer_id,
                channel=r.channel,
                status=r.status,
                message_count=int(r.message_count or 0),
                flagged_count=int(r.flagged_count or 0),
                first_message_at=r.first_message_at,
                last_message_at=r.last_message_at,
                created_at=r.created_at,
            )
            for r in rows
        ]

        await BankingService.record_audit(
            db,
            user,
            event_type="ADMIN_SETTINGS_CHAT_HISTORY_VIEW",
            target_resource="admin:settings:chat_history",
            status="SUCCESS",
            details={
                "channel": channel,
                "status": status_filter,
                "page": page,
                "row_count": len(items),
                "metadata_only": True,
                "viewed_at": datetime.now(UTC).isoformat(),
            },
        )
        await db.commit()

        return PaginatedResult[ChatHistoryMetadataItem](
            items=items,
            total=total,
            page=page,
            page_size=page_size,
        )

    @classmethod
    async def step_up_chat_unmask(
        cls,
        db: AsyncSession,
        user: AuthenticatedUser,
        *,
        mfa_code: str | None,
        reason: str | None,
    ) -> ChatUnmaskStepUpResponse:
        min_len = await cls._get_min_reason_length(db, user.tenant_id)
        clean_reason = (reason or "").strip()
        if len(clean_reason) < min_len:
            await BankingService.record_audit(
                db,
                user,
                event_type="ADMIN_SETTINGS_CHAT_UNMASK_STEPUP_DENIED",
                target_resource="admin:settings:chat_history:step-up",
                status="DENIED",
                details={"reason": "STATED_REASON_TOO_SHORT", "min_length": min_len},
            )
            await db.commit()
            raise ValidationRuleError(
                f"A stated reason of at least {min_len} characters is required to view chat text."
            )

        mfa_ok = await get_mfa_provider(settings).verify(
            user_id=user.user_id,
            action="admin_chat_unmask",
            code=mfa_code,
        )
        if not mfa_ok:
            await BankingService.record_audit(
                db,
                user,
                event_type="ADMIN_SETTINGS_CHAT_UNMASK_STEPUP_DENIED",
                target_resource="admin:settings:chat_history:step-up",
                status="DENIED",
                details={"reason": "MFA_STEPUP_FAILED"},
            )
            await db.commit()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Separate MFA step-up verification failed for chat history unmask",
            )

        ttl = 180
        token = issue_chat_unmask_token(user, ttl_seconds=ttl)
        await BankingService.record_audit(
            db,
            user,
            event_type="ADMIN_SETTINGS_CHAT_UNMASK_STEPUP_SUCCESS",
            target_resource="admin:settings:chat_history:step-up",
            status="SUCCESS",
            details={"stated_reason": clean_reason, "expires_in_seconds": ttl},
        )
        await db.commit()
        return ChatUnmaskStepUpResponse(
            chat_stepup_token=token,
            stated_reason=clean_reason,
            expires_in_seconds=ttl,
        )

    @classmethod
    async def view_unmasked_conversation(
        cls,
        db: AsyncSession,
        user: AuthenticatedUser,
        *,
        conversation_id: str,
        chat_stepup_token: str | None,
        reason: str | None,
    ) -> ChatUnmaskedConversationResponse:
        if not chat_stepup_token or not verify_chat_unmask_token(chat_stepup_token, user):
            await BankingService.record_audit(
                db,
                user,
                event_type="ADMIN_SETTINGS_CHAT_UNMASKED_DENIED",
                target_resource=f"admin:settings:chat_history:{conversation_id}",
                status="DENIED",
                details={"reason": "SEPARATE_CHAT_STEPUP_REQUIRED"},
            )
            await db.commit()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Separate chat-unmask MFA step-up token is required",
            )

        min_len = await cls._get_min_reason_length(db, user.tenant_id)
        clean_reason = (reason or "").strip()
        if len(clean_reason) < min_len:
            await BankingService.record_audit(
                db,
                user,
                event_type="ADMIN_SETTINGS_CHAT_UNMASKED_DENIED",
                target_resource=f"admin:settings:chat_history:{conversation_id}",
                status="DENIED",
                details={"reason": "STATED_REASON_REQUIRED", "min_length": min_len},
            )
            await db.commit()
            raise ValidationRuleError(
                f"A stated reason of at least {min_len} characters is required to view chat text."
            )

        conv = (
            await db.execute(
                select(Conversation).where(
                    Conversation.id == conversation_id,
                    Conversation.tenant_id == user.tenant_id,
                )
            )
        ).scalar_one_or_none()
        if conv is None:
            raise ResourceNotFoundError(f"Conversation '{conversation_id}' not found.")

        msg_rows = (
            await db.execute(
                select(Message)
                .where(
                    Message.conversation_id == conv.id,
                    Message.tenant_id == user.tenant_id,
                )
                .order_by(Message.created_at.asc(), Message.id.asc())
            )
        ).scalars().all()

        now = datetime.now(UTC)
        await BankingService.record_audit(
            db,
            user,
            event_type="ADMIN_SETTINGS_CHAT_UNMASKED_VIEW",
            target_resource=f"admin:settings:chat_history:{conv.id}",
            status="SUCCESS",
            details={
                "conversation_id": conv.id,
                "stated_reason": clean_reason,
                "message_count": len(msg_rows),
                "viewed_at": now.isoformat(),
            },
        )
        await db.commit()

        return ChatUnmaskedConversationResponse(
            conversation_id=conv.id,
            channel=conv.channel,
            status=conv.status,
            stated_reason=clean_reason,
            viewed_by_user_id=user.user_id,
            viewed_at=now,
            messages=[
                ChatUnmaskedMessageItem(
                    id=m.id,
                    sender_type=m.sender_type,
                    content=m.content,
                    is_flagged=m.is_flagged,
                    created_at=m.created_at,
                )
                for m in msg_rows
            ],
        )
