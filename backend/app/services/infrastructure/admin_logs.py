"""Read-only, PII-redacted admin log, transfer tracking, agent activity, step-up, and retention service."""

import base64
import hashlib
import hmac
import json
import re
import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import HTTPException, Response, status
from pydantic import BaseModel
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthenticatedUser
from app.core.config import settings
from app.core.mfa import get_mfa_provider
from app.models.banking import BankAccount, BankTransfer, RiskAlert
from app.models.customer import Customer
from app.models.enterprise import AuditLog
from app.models.tool import ToolExecution
from app.services.banking.service import BankingService
from app.services.privacy.redaction import RedactionService

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_SENSITIVE_KEYS = frozenset(
    {
        "actor_email",
        "email",
        "full_name",
        "name",
        "national_id",
        "nid",
        "ssn",
        "card_number",
        "pan",
        "account_number",
        "iban",
        "phone",
        "password",
        "secret",
        "token",
    }
)


class PaginatedResult[TItem](BaseModel):
    items: list[TItem]
    total: int
    page: int
    page_size: int


class AdminAuditLogItem(BaseModel):
    id: str
    tenant_id: str
    actor_id: str
    actor_role: str
    event_type: str
    target_resource: str
    status: str
    details: dict[str, Any] | None = None
    prev_hash: str | None = None
    event_hash: str
    chain_seq: int
    created_at: datetime


class TransferTrackingItem(BaseModel):
    id: str
    from_account_masked: str
    to_account_masked: str
    amount_minor: int
    currency: str
    status: str
    blocking_check: str | None = None
    risk_score: int
    is_cross_border: bool
    reference_redacted: str | None = None
    created_at: datetime


class AgentActivityItem(BaseModel):
    id: str
    step_name: str
    caller_agent: str
    tool_name: str
    actor_id: str
    requested_by_role: str | None = None
    risk_level: str
    status: str
    duration_ms: float
    error_summary: str | None = None
    created_at: datetime


class LimitChangeItem(BaseModel):
    id: str
    actor_id: str
    actor_role: str
    event_type: str
    target_resource: str
    status: str
    details: dict[str, Any] | None = None
    created_at: datetime


class LogsStepUpResponse(BaseModel):
    stepup_token: str
    idle_timeout_minutes: int
    expires_in_seconds: int


class LogPurgeResponse(BaseModel):
    purged_tool_executions: int
    retention_days: int
    cutoff_iso: str


def issue_logs_stepup_token(
    user: AuthenticatedUser,
    *,
    idle_timeout_minutes: int | None = None,
    now_ts: int | None = None,
) -> str:
    """Issue a short-lived HMAC-signed token bound to admin user, tenant, and idle window."""
    ttl_minutes = idle_timeout_minutes if idle_timeout_minutes is not None else settings.LOGS_STEPUP_IDLE_TIMEOUT_MINUTES
    issued_at = now_ts if now_ts is not None else int(time.time())
    payload = {
        "sub": user.user_id,
        "tenant_id": user.tenant_id,
        "role": user.role,
        "scope": "admin_logs",
        "iat": issued_at,
        "exp": issued_at + (ttl_minutes * 60),
    }
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode()
    b64_payload = base64.urlsafe_b64encode(raw).decode().rstrip("=")
    sig = hmac.new(settings.SECRET_KEY.encode(), b64_payload.encode(), hashlib.sha256).hexdigest()
    return f"{b64_payload}.{sig}"


def verify_logs_stepup_token(
    token: str,
    user: AuthenticatedUser,
    *,
    now_ts: int | None = None,
) -> bool:
    """Verify HMAC signature, scope, user/tenant binding, and idle expiry."""
    if "." not in token:
        return False
    b64_payload, sig = token.split(".", 1)
    expected_sig = hmac.new(settings.SECRET_KEY.encode(), b64_payload.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected_sig):
        return False
    try:
        padding = "=" * (-len(b64_payload) % 4)
        payload = json.loads(base64.urlsafe_b64decode(b64_payload + padding).decode())
    except (ValueError, UnicodeDecodeError, json.JSONDecodeError):
        return False
    current = now_ts if now_ts is not None else int(time.time())
    return (
        payload.get("scope") == "admin_logs"
        and payload.get("sub") == user.user_id
        and payload.get("tenant_id") == user.tenant_id
        and payload.get("role") == "admin"
        and isinstance(payload.get("exp"), int)
        and current < payload["exp"]
    )


async def enforce_logs_stepup(
    current_user: AuthenticatedUser,
    db: AsyncSession,
    response: Response,
    x_logs_stepup_token: str | None,
    x_mfa_code: str | None,
    *,
    action: str = "admin_logs_access",
    target_resource: str = "admin:logs:step-up",
) -> None:
    """Validate and slide-refresh the shared admin MFA step-up token."""
    if x_logs_stepup_token and verify_logs_stepup_token(x_logs_stepup_token, current_user):
        response.headers["X-Logs-Stepup-Token"] = issue_logs_stepup_token(current_user)
        return
    if x_mfa_code:
        mfa_ok = await get_mfa_provider(settings).verify(
            user_id=current_user.user_id,
            action=action,
            code=x_mfa_code,
        )
        if mfa_ok:
            response.headers["X-Logs-Stepup-Token"] = issue_logs_stepup_token(current_user)
            return

    await BankingService.record_audit(
        db,
        current_user,
        event_type="ADMIN_LOGS_STEPUP_REQUIRED",
        target_resource=target_resource,
        status="DENIED",
        details={"reason": "stepup_missing_or_expired", "action": action},
    )
    await db.commit()
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="MFA step-up verification required or logs session expired",
    )


_LIMIT_CHANGE_EVENT_TYPES = (
    "LIMIT_REQUEST",
    "LIMIT_APPROVE",
    "LIMIT_REJECT",
    "LIMIT_APPROVED",
    "LIMIT_REJECTED",
    "LIMIT_CREATED",
    "LIMIT_CHANGE",
)


def _redact_text(
    value: str,
    *,
    redactor: RedactionService,
    tenant_id: str,
    session_id: str,
    user_id: str,
    known_names: tuple[str, ...],
) -> str:
    redacted = redactor.redact(
        value,
        tenant_id=tenant_id,
        session_id=session_id,
        user_id=user_id,
        known_names=known_names,
    ).redacted_text
    return _EMAIL_RE.sub("[PII_EMAIL]", redacted)


def _redact_obj(
    obj: Any,
    *,
    redactor: RedactionService,
    tenant_id: str,
    session_id: str,
    user_id: str,
    known_names: tuple[str, ...],
) -> Any:
    if isinstance(obj, str):
        return _redact_text(
            obj,
            redactor=redactor,
            tenant_id=tenant_id,
            session_id=session_id,
            user_id=user_id,
            known_names=known_names,
        )
    if isinstance(obj, list):
        return [
            _redact_obj(
                item,
                redactor=redactor,
                tenant_id=tenant_id,
                session_id=session_id,
                user_id=user_id,
                known_names=known_names,
            )
            for item in obj
        ]
    if isinstance(obj, dict):
        sanitized: dict[str, Any] = {}
        for k, v in obj.items():
            key_str = str(k)
            if key_str.lower() in _SENSITIVE_KEYS:
                sanitized[key_str] = "[REDACTED]"
            else:
                sanitized[key_str] = _redact_obj(
                    v,
                    redactor=redactor,
                    tenant_id=tenant_id,
                    session_id=session_id,
                    user_id=user_id,
                    known_names=known_names,
                )
        return sanitized
    return obj


async def _load_known_customer_names(db: AsyncSession, tenant_id: str) -> tuple[str, ...]:
    res = await db.execute(select(Customer.name).where(Customer.tenant_id == tenant_id))
    return tuple(name for name in res.scalars().all() if isinstance(name, str) and name.strip())


class AdminLogTrackingService:
    """Read-only, PII-redacted admin queries with mandatory view auditing."""

    @classmethod
    async def query_audit_logs(
        cls,
        db: AsyncSession,
        user: AuthenticatedUser,
        *,
        event_type: str | None = None,
        actor_role: str | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResult[AdminAuditLogItem]:
        filters = [AuditLog.tenant_id == user.tenant_id]
        if event_type:
            filters.append(AuditLog.event_type == event_type)
        if actor_role:
            filters.append(AuditLog.actor_role == actor_role)
        if date_from is not None:
            filters.append(AuditLog.created_at >= date_from)
        if date_to is not None:
            filters.append(AuditLog.created_at <= date_to)

        total = int((await db.execute(select(func.count(AuditLog.id)).where(*filters))).scalar() or 0)
        offset = (page - 1) * page_size
        rows = (
            await db.execute(
                select(AuditLog)
                .where(*filters)
                .order_by(AuditLog.chain_seq.desc(), AuditLog.created_at.desc(), AuditLog.id.desc())
                .offset(offset)
                .limit(page_size)
            )
        ).scalars().all()

        known_names = await _load_known_customer_names(db, user.tenant_id)
        redactor = RedactionService()
        session_id = f"admin-logs-{uuid.uuid4().hex}"

        items = [
            AdminAuditLogItem(
                id=row.id,
                tenant_id=row.tenant_id,
                actor_id=row.actor_id,
                actor_role=row.actor_role,
                event_type=row.event_type,
                target_resource=_redact_text(
                    row.target_resource,
                    redactor=redactor,
                    tenant_id=user.tenant_id,
                    session_id=session_id,
                    user_id=user.id,
                    known_names=known_names,
                ),
                status=row.status,
                details=_redact_obj(
                    row.details,
                    redactor=redactor,
                    tenant_id=user.tenant_id,
                    session_id=session_id,
                    user_id=user.id,
                    known_names=known_names,
                )
                if row.details is not None
                else None,
                prev_hash=row.prev_hash,
                event_hash=row.event_hash,
                chain_seq=row.chain_seq,
                created_at=row.created_at,
            )
            for row in rows
        ]

        await BankingService.record_audit(
            db,
            user,
            event_type="ADMIN_LOGS_VIEW",
            target_resource="admin:logs",
            status="SUCCESS",
            details={
                "filters": {
                    "event_type": event_type,
                    "actor_role": actor_role,
                    "date_from": date_from.isoformat() if date_from else None,
                    "date_to": date_to.isoformat() if date_to else None,
                },
                "page": page,
                "page_size": page_size,
            },
        )
        await db.commit()
        return PaginatedResult(items=items, total=total, page=page, page_size=page_size)

    @classmethod
    async def query_transfer_tracking(
        cls,
        db: AsyncSession,
        user: AuthenticatedUser,
        *,
        status_filter: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResult[TransferTrackingItem]:
        filters = [BankTransfer.tenant_id == user.tenant_id]
        if status_filter:
            filters.append(BankTransfer.status == status_filter)

        total = int((await db.execute(select(func.count(BankTransfer.id)).where(*filters))).scalar() or 0)
        offset = (page - 1) * page_size
        transfers = (
            await db.execute(
                select(BankTransfer)
                .where(*filters)
                .order_by(BankTransfer.created_at.desc(), BankTransfer.id.desc())
                .offset(offset)
                .limit(page_size)
            )
        ).scalars().all()

        acct_ids = {t.from_account_id for t in transfers} | {t.to_account_id for t in transfers}
        masked_map: dict[str, str] = {}
        if acct_ids:
            accts = (
                await db.execute(
                    select(BankAccount).where(
                        BankAccount.tenant_id == user.tenant_id,
                        BankAccount.id.in_(acct_ids),
                    )
                )
            ).scalars().all()
            masked_map = {a.id: a.account_number_masked for a in accts}

        xfer_ids = [t.id for t in transfers]
        alert_map: dict[str, str] = {}
        if xfer_ids:
            alerts = (
                await db.execute(
                    select(RiskAlert)
                    .where(
                        RiskAlert.tenant_id == user.tenant_id,
                        RiskAlert.transfer_id.in_(xfer_ids),
                    )
                    .order_by(RiskAlert.created_at.desc())
                )
            ).scalars().all()
            for alert in alerts:
                if alert.transfer_id and alert.transfer_id not in alert_map:
                    alert_map[alert.transfer_id] = alert.summary

        known_names = await _load_known_customer_names(db, user.tenant_id)
        redactor = RedactionService()
        session_id = f"admin-tracking-{uuid.uuid4().hex}"

        items: list[TransferTrackingItem] = []
        for t in transfers:
            raw_blocking = t.rejection_reason or alert_map.get(t.id)
            if not raw_blocking and t.is_cross_border:
                raw_blocking = "cross_border_disabled"
            blocking_check = (
                _redact_text(
                    raw_blocking,
                    redactor=redactor,
                    tenant_id=user.tenant_id,
                    session_id=session_id,
                    user_id=user.id,
                    known_names=known_names,
                )
                if raw_blocking
                else None
            )
            ref_redacted = (
                _redact_text(
                    t.reference,
                    redactor=redactor,
                    tenant_id=user.tenant_id,
                    session_id=session_id,
                    user_id=user.id,
                    known_names=known_names,
                )
                if t.reference
                else None
            )
            items.append(
                TransferTrackingItem(
                    id=t.id,
                    from_account_masked=masked_map.get(t.from_account_id, "****"),
                    to_account_masked=masked_map.get(t.to_account_id, "****"),
                    amount_minor=t.amount_minor,
                    currency=t.currency,
                    status=t.status,
                    blocking_check=blocking_check,
                    risk_score=t.risk_score,
                    is_cross_border=t.is_cross_border,
                    reference_redacted=ref_redacted,
                    created_at=t.created_at,
                )
            )

        await BankingService.record_audit(
            db,
            user,
            event_type="ADMIN_TRANSFER_TRACKING_VIEW",
            target_resource="admin:transfers:tracking",
            status="SUCCESS",
            details={
                "filters": {"status": status_filter},
                "page": page,
                "page_size": page_size,
            },
        )
        await db.commit()
        return PaginatedResult(items=items, total=total, page=page, page_size=page_size)

    @classmethod
    async def query_agent_activity(
        cls,
        db: AsyncSession,
        user: AuthenticatedUser,
        *,
        status_filter: str | None = None,
        tool_name: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResult[AgentActivityItem]:
        filters = [ToolExecution.tenant_id == user.tenant_id]
        if status_filter:
            filters.append(ToolExecution.status == status_filter)
        if tool_name:
            filters.append(ToolExecution.tool_name == tool_name)

        total = int((await db.execute(select(func.count(ToolExecution.id)).where(*filters))).scalar() or 0)
        offset = (page - 1) * page_size
        rows = (
            await db.execute(
                select(ToolExecution)
                .where(*filters)
                .order_by(ToolExecution.created_at.desc(), ToolExecution.id.desc())
                .offset(offset)
                .limit(page_size)
            )
        ).scalars().all()

        known_names = await _load_known_customer_names(db, user.tenant_id)
        redactor = RedactionService()
        session_id = f"admin-agent-activity-{uuid.uuid4().hex}"

        items = [
            AgentActivityItem(
                id=row.id,
                step_name="tool_call",
                caller_agent=row.caller_agent,
                tool_name=row.tool_name,
                actor_id=row.requested_by_user_id or row.caller_id,
                requested_by_role=row.requested_by_role,
                risk_level=row.risk_level,
                status=row.status,
                duration_ms=row.duration_ms,
                error_summary=_redact_text(
                    row.error_message,
                    redactor=redactor,
                    tenant_id=user.tenant_id,
                    session_id=session_id,
                    user_id=user.id,
                    known_names=known_names,
                )
                if row.error_message
                else None,
                created_at=row.created_at,
            )
            for row in rows
        ]

        await BankingService.record_audit(
            db,
            user,
            event_type="ADMIN_AGENT_ACTIVITY_VIEW",
            target_resource="admin:agent-activity",
            status="SUCCESS",
            details={
                "filters": {"status": status_filter, "tool_name": tool_name},
                "page": page,
                "page_size": page_size,
            },
        )
        await db.commit()
        return PaginatedResult(items=items, total=total, page=page, page_size=page_size)

    @classmethod
    async def query_limit_changes(
        cls,
        db: AsyncSession,
        user: AuthenticatedUser,
        *,
        event_type: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResult[LimitChangeItem]:
        filters = [
            AuditLog.tenant_id == user.tenant_id,
            AuditLog.event_type.in_(_LIMIT_CHANGE_EVENT_TYPES),
        ]
        if event_type:
            filters.append(AuditLog.event_type == event_type)

        total = int((await db.execute(select(func.count(AuditLog.id)).where(*filters))).scalar() or 0)
        offset = (page - 1) * page_size
        rows = (
            await db.execute(
                select(AuditLog)
                .where(*filters)
                .order_by(AuditLog.chain_seq.desc(), AuditLog.created_at.desc(), AuditLog.id.desc())
                .offset(offset)
                .limit(page_size)
            )
        ).scalars().all()

        known_names = await _load_known_customer_names(db, user.tenant_id)
        redactor = RedactionService()
        session_id = f"admin-limit-changes-{uuid.uuid4().hex}"

        items = [
            LimitChangeItem(
                id=row.id,
                actor_id=row.actor_id,
                actor_role=row.actor_role,
                event_type=row.event_type,
                target_resource=_redact_text(
                    row.target_resource,
                    redactor=redactor,
                    tenant_id=user.tenant_id,
                    session_id=session_id,
                    user_id=user.id,
                    known_names=known_names,
                ),
                status=row.status,
                details=_redact_obj(
                    row.details,
                    redactor=redactor,
                    tenant_id=user.tenant_id,
                    session_id=session_id,
                    user_id=user.id,
                    known_names=known_names,
                )
                if row.details is not None
                else None,
                created_at=row.created_at,
            )
            for row in rows
        ]

        await BankingService.record_audit(
            db,
            user,
            event_type="ADMIN_LIMIT_CHANGES_VIEW",
            target_resource="admin:limit-changes",
            status="SUCCESS",
            details={
                "filters": {"event_type": event_type},
                "page": page,
                "page_size": page_size,
            },
        )
        await db.commit()
        return PaginatedResult(items=items, total=total, page=page, page_size=page_size)

    @classmethod
    async def purge_expired_logs(
        cls,
        db: AsyncSession,
        user: AuthenticatedUser,
        *,
        retention_days: int | None = None,
        now: datetime | None = None,
    ) -> LogPurgeResponse:
        """Delete tool execution records older than retention_days and audit the purge."""
        effective_days = retention_days if retention_days is not None else settings.LOG_RETENTION_DAYS
        current_time = now or datetime.now(UTC)
        cutoff = current_time - timedelta(days=effective_days)

        count_stmt = select(func.count(ToolExecution.id)).where(
            ToolExecution.tenant_id == user.tenant_id,
            ToolExecution.created_at < cutoff,
        )
        purged_count = int((await db.execute(count_stmt)).scalar() or 0)
        if purged_count > 0:
            await db.execute(
                delete(ToolExecution).where(
                    ToolExecution.tenant_id == user.tenant_id,
                    ToolExecution.created_at < cutoff,
                )
            )

        cutoff_iso = cutoff.isoformat()
        await BankingService.record_audit(
            db,
            user,
            event_type="LOG_RETENTION_PURGE",
            target_resource="admin:logs:retention",
            status="SUCCESS",
            details={
                "retention_days": effective_days,
                "cutoff_iso": cutoff_iso,
                "purged_tool_executions": purged_count,
            },
        )
        await db.commit()
        return LogPurgeResponse(
            purged_tool_executions=purged_count,
            retention_days=effective_days,
            cutoff_iso=cutoff_iso,
        )
