"""Admin settings console Phase 3: server-generated masked reports (CSV & PDF) with audit trail."""

import csv
import io
import json
import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthenticatedUser
from app.models.admin_settings import REPORT_TYPES, AdminGeneratedReport, AdminSetting
from app.models.banking import BankAccount, BankTransaction
from app.models.conversation import Conversation, Message
from app.models.customer import Customer
from app.models.enterprise import AuditLog
from app.models.user import User
from app.services.banking.service import BankingService, ValidationRuleError, mask_email
from app.services.infrastructure.admin_logs import PaginatedResult, _redact_text
from app.services.privacy.redaction import RedactionService

ReportType = Literal["users", "transactions", "chat_history", "logs"]
ExportFormat = Literal["json", "csv", "pdf"]

_SAFE_TEXT_MAX_LEN = 120


class AdminReportRecordItem(BaseModel):
    id: str
    report_type: str
    export_format: str
    generated_by_user_id: str
    generated_by_role: str
    filters: dict[str, Any]
    row_count: int
    generated_at: datetime


class AdminReportPreviewResponse(BaseModel):
    report: AdminReportRecordItem
    columns: list[str]
    rows: list[dict[str, Any]]


@dataclass(frozen=True)
class RenderedReportFile:
    report: AdminReportRecordItem
    filename: str
    media_type: str
    content: bytes


@dataclass(frozen=True)
class _SensitiveLiterals:
    names: tuple[str, ...]
    exact_secrets: tuple[str, ...]


def _parse_iso_datetime(raw: str | None, field_name: str) -> datetime | None:
    if not raw or not raw.strip():
        return None
    normalized = raw.strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise ValidationRuleError(f"Invalid ISO datetime for '{field_name}'.") from exc
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed


async def _load_sensitive_literals(db: AsyncSession, tenant_id: str) -> _SensitiveLiterals:
    cust_rows = (
        await db.execute(
            select(
                Customer.name,
                Customer.email,
                Customer.phone,
                Customer.profile_metadata,
            ).where(Customer.tenant_id == tenant_id)
        )
    ).all()
    user_rows = (
        await db.execute(
            select(User.full_name, User.email).where(User.tenant_id == tenant_id)
        )
    ).all()

    names: list[str] = []
    secrets: list[str] = []
    for name, email, phone, meta in cust_rows:
        if isinstance(name, str) and name.strip():
            names.append(name.strip())
        if isinstance(email, str) and email.strip():
            secrets.append(email.strip())
        if isinstance(phone, str) and phone.strip():
            secrets.append(phone.strip())
        if isinstance(meta, dict):
            for key in ("national_id", "national_id_full", "ssn", "passport_number"):
                val = meta.get(key)
                if isinstance(val, str) and val.strip():
                    secrets.append(val.strip())

    for full_name, email in user_rows:
        if isinstance(full_name, str) and full_name.strip():
            names.append(full_name.strip())
        if isinstance(email, str) and email.strip():
            secrets.append(email.strip())

    # Sort longest first to avoid partial substring remnants
    unique_names = tuple(sorted(set(names), key=len, reverse=True))
    unique_secrets = tuple(sorted(set(secrets), key=len, reverse=True))
    return _SensitiveLiterals(names=unique_names, exact_secrets=unique_secrets)


def _scrub_report_text(
    value: str | None,
    *,
    redactor: RedactionService,
    tenant_id: str,
    user_id: str,
    literals: _SensitiveLiterals,
    session_id: str,
) -> str:
    if not value:
        return ""
    cleaned = _redact_text(
        value,
        redactor=redactor,
        tenant_id=tenant_id,
        session_id=session_id,
        user_id=user_id,
        known_names=literals.names,
    )
    for secret in literals.exact_secrets:
        if len(secret) >= 4:
            cleaned = re.sub(re.escape(secret), "[PII_REDACTED]", cleaned, flags=re.IGNORECASE)
    return cleaned[:_SAFE_TEXT_MAX_LEN]


def _neutralize_csv_cell(value: Any) -> Any:
    if isinstance(value, str) and value:
        if value[0] in ("=", "+", "@", "\t", "\r"):
            return f"'{value}"
        if value[0] == "-" and len(value) > 1 and not value[1].isdigit():
            return f"'{value}"
    return value


def _to_record_item(row: AdminGeneratedReport) -> AdminReportRecordItem:
    return AdminReportRecordItem(
        id=row.id,
        report_type=row.report_type,
        export_format=row.export_format,
        generated_by_user_id=row.generated_by_user_id,
        generated_by_role=row.generated_by_role,
        filters=dict(row.filters_json or {}),
        row_count=row.row_count,
        generated_at=row.generated_at,
    )


class AdminSettingsReportsService:
    """Generates masked reports (users, transactions, chat metadata, logs) in JSON, CSV, or PDF."""

    @classmethod
    async def _get_max_report_rows(cls, db: AsyncSession, tenant_id: str) -> int:
        row = (
            await db.execute(
                select(AdminSetting).where(
                    AdminSetting.tenant_id == tenant_id,
                    AdminSetting.section == "reports",
                    AdminSetting.setting_key == "max_report_rows",
                )
            )
        ).scalar_one_or_none()
        if row and isinstance(row.value_json, dict):
            raw = row.value_json.get("value")
            if isinstance(raw, int) and not isinstance(raw, bool) and 10 <= raw <= 10000:
                return raw
        return 1000

    @classmethod
    async def _query_report_rows(
        cls,
        db: AsyncSession,
        user: AuthenticatedUser,
        *,
        report_type: str,
        filters: dict[str, str],
        limit_rows: int,
    ) -> tuple[list[str], list[dict[str, Any]], dict[str, Any]]:
        if report_type not in REPORT_TYPES:
            raise ValidationRuleError(f"Unsupported report_type '{report_type}'.")

        applied_filters: dict[str, Any] = {}
        literals = await _load_sensitive_literals(db, user.tenant_id)
        redactor = RedactionService()
        session_id = f"report_{report_type}_{uuid.uuid4()}"

        if report_type == "users":
            columns = ["user_id", "email_masked", "role", "status", "last_login_at", "created_at"]
            stmt = select(User).where(User.tenant_id == user.tenant_id)
            if role_val := filters.get("role", "").strip():
                applied_filters["role"] = role_val
                stmt = stmt.where(User.role == role_val)
            if status_val := filters.get("status", "").strip().lower():
                if status_val not in ("active", "disabled"):
                    raise ValidationRuleError("Users status filter must be 'active' or 'disabled'.")
                applied_filters["status"] = status_val
                stmt = stmt.where(User.is_active == (status_val == "active"))
            rows = (
                await db.execute(stmt.order_by(User.created_at.asc(), User.id.asc()).limit(limit_rows))
            ).scalars().all()
            data = [
                {
                    "user_id": u.id,
                    "email_masked": mask_email(u.email) or "***",
                    "role": u.role,
                    "status": "active" if u.is_active else "disabled",
                    "last_login_at": u.last_login_at.isoformat() if u.last_login_at else "",
                    "created_at": u.created_at.isoformat(),
                }
                for u in rows
            ]
            return columns, data, applied_filters

        if report_type == "transactions":
            columns = [
                "transaction_id",
                "account_masked",
                "tx_type",
                "amount_minor",
                "currency",
                "counterparty_masked",
                "description_redacted",
                "occurred_at",
            ]
            acct_rows = (
                await db.execute(
                    select(BankAccount.id, BankAccount.account_number_masked).where(
                        BankAccount.tenant_id == user.tenant_id
                    )
                )
            ).all()
            acct_map = {str(aid): str(masked) for aid, masked in acct_rows}

            stmt_tx = select(BankTransaction).where(BankTransaction.tenant_id == user.tenant_id)
            if tx_type := filters.get("tx_type", "").strip():
                applied_filters["tx_type"] = tx_type
                stmt_tx = stmt_tx.where(BankTransaction.tx_type == tx_type)
            if currency := filters.get("currency", "").strip().upper():
                applied_filters["currency"] = currency
                stmt_tx = stmt_tx.where(BankTransaction.currency == currency)
            if dt_from := _parse_iso_datetime(filters.get("date_from"), "date_from"):
                applied_filters["date_from"] = dt_from.isoformat()
                stmt_tx = stmt_tx.where(BankTransaction.occurred_at >= dt_from)
            if dt_to := _parse_iso_datetime(filters.get("date_to"), "date_to"):
                applied_filters["date_to"] = dt_to.isoformat()
                stmt_tx = stmt_tx.where(BankTransaction.occurred_at <= dt_to)

            tx_rows = (
                await db.execute(
                    stmt_tx.order_by(BankTransaction.occurred_at.desc(), BankTransaction.id.desc()).limit(limit_rows)
                )
            ).scalars().all()
            tx_data: list[dict[str, Any]] = [
                {
                    "transaction_id": tx.id,
                    "account_masked": acct_map.get(tx.account_id, "****"),
                    "tx_type": tx.tx_type,
                    "amount_minor": tx.amount_minor,
                    "currency": tx.currency,
                    "counterparty_masked": _scrub_report_text(
                        tx.counterparty_masked or "",
                        redactor=redactor,
                        tenant_id=user.tenant_id,
                        user_id=user.user_id,
                        literals=literals,
                        session_id=session_id,
                    ),
                    "description_redacted": _scrub_report_text(
                        tx.description,
                        redactor=redactor,
                        tenant_id=user.tenant_id,
                        user_id=user.user_id,
                        literals=literals,
                        session_id=session_id,
                    ),
                    "occurred_at": tx.occurred_at.isoformat(),
                }
                for tx in tx_rows
            ]
            return columns, tx_data, applied_filters

        if report_type == "chat_history":
            columns = [
                "conversation_id",
                "customer_id",
                "channel",
                "status",
                "message_count",
                "flagged_count",
                "first_message_at",
                "last_message_at",
                "created_at",
            ]
            flagged_sum = func.coalesce(
                func.sum(case((Message.is_flagged.is_(True), 1), else_=0)), 0
            )
            stmt_chat = (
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
                .where(Conversation.tenant_id == user.tenant_id)
                .group_by(
                    Conversation.id,
                    Conversation.customer_id,
                    Conversation.channel,
                    Conversation.status,
                    Conversation.created_at,
                )
            )
            if channel := filters.get("channel", "").strip():
                applied_filters["channel"] = channel
                stmt_chat = stmt_chat.where(Conversation.channel == channel)
            if status_val := filters.get("status", "").strip():
                applied_filters["status"] = status_val
                stmt_chat = stmt_chat.where(Conversation.status == status_val)
            if dt_from := _parse_iso_datetime(filters.get("date_from"), "date_from"):
                applied_filters["date_from"] = dt_from.isoformat()
                stmt_chat = stmt_chat.where(Conversation.created_at >= dt_from)
            if dt_to := _parse_iso_datetime(filters.get("date_to"), "date_to"):
                applied_filters["date_to"] = dt_to.isoformat()
                stmt_chat = stmt_chat.where(Conversation.created_at <= dt_to)

            chat_rows = (
                await db.execute(stmt_chat.order_by(Conversation.created_at.desc()).limit(limit_rows))
            ).all()
            chat_data: list[dict[str, Any]] = [
                {
                    "conversation_id": r.id,
                    "customer_id": r.customer_id,
                    "channel": r.channel,
                    "status": r.status,
                    "message_count": int(r.message_count or 0),
                    "flagged_count": int(r.flagged_count or 0),
                    "first_message_at": r.first_message_at.isoformat() if r.first_message_at else "",
                    "last_message_at": r.last_message_at.isoformat() if r.last_message_at else "",
                    "created_at": r.created_at.isoformat(),
                }
                for r in chat_rows
            ]
            return columns, chat_data, applied_filters

        # report_type == "logs"
        columns = [
            "log_id",
            "chain_seq",
            "actor_id",
            "actor_role",
            "event_type",
            "target_resource_redacted",
            "status",
            "created_at",
        ]
        stmt_log = select(AuditLog).where(AuditLog.tenant_id == user.tenant_id)
        if event_type := filters.get("event_type", "").strip():
            applied_filters["event_type"] = event_type
            stmt_log = stmt_log.where(AuditLog.event_type == event_type)
        if actor_role := filters.get("actor_role", "").strip():
            applied_filters["actor_role"] = actor_role
            stmt_log = stmt_log.where(AuditLog.actor_role == actor_role)
        if status_val := filters.get("status", "").strip():
            applied_filters["status"] = status_val
            stmt_log = stmt_log.where(AuditLog.status == status_val)
        if dt_from := _parse_iso_datetime(filters.get("date_from"), "date_from"):
            applied_filters["date_from"] = dt_from.isoformat()
            stmt_log = stmt_log.where(AuditLog.created_at >= dt_from)
        if dt_to := _parse_iso_datetime(filters.get("date_to"), "date_to"):
            applied_filters["date_to"] = dt_to.isoformat()
            stmt_log = stmt_log.where(AuditLog.created_at <= dt_to)

        log_rows = (
            await db.execute(
                stmt_log.order_by(AuditLog.chain_seq.desc(), AuditLog.created_at.desc()).limit(limit_rows)
            )
        ).scalars().all()
        log_data: list[dict[str, Any]] = [
            {
                "log_id": log.id,
                "chain_seq": log.chain_seq,
                "actor_id": log.actor_id,
                "actor_role": log.actor_role,
                "event_type": log.event_type,
                "target_resource_redacted": _scrub_report_text(
                    log.target_resource,
                    redactor=redactor,
                    tenant_id=user.tenant_id,
                    user_id=user.user_id,
                    literals=literals,
                    session_id=session_id,
                ),
                "status": log.status,
                "created_at": log.created_at.isoformat(),
            }
            for log in log_rows
        ]
        return columns, log_data, applied_filters

    @classmethod
    async def generate_report(
        cls,
        db: AsyncSession,
        user: AuthenticatedUser,
        *,
        report_type: str,
        export_format: str = "json",
        filters: dict[str, str] | None = None,
    ) -> AdminReportPreviewResponse:
        if export_format not in ("json", "csv", "pdf"):
            raise ValidationRuleError("export_format must be one of: json, csv, pdf.")
        max_rows = await cls._get_max_report_rows(db, user.tenant_id)
        columns, rows, applied_filters = await cls._query_report_rows(
            db,
            user,
            report_type=report_type,
            filters=filters or {},
            limit_rows=max_rows,
        )
        now = datetime.now(UTC)
        rec = AdminGeneratedReport(
            id=str(uuid.uuid4()),
            tenant_id=user.tenant_id,
            report_type=report_type,
            export_format=export_format,
            generated_by_user_id=user.user_id,
            generated_by_role=user.role,
            filters_json=applied_filters,
            row_count=len(rows),
            generated_at=now,
        )
        db.add(rec)
        await db.flush()

        await BankingService.record_audit(
            db,
            user,
            event_type="ADMIN_SETTINGS_REPORT_GENERATED",
            target_resource=f"admin:settings:reports:{report_type}",
            status="SUCCESS",
            details={
                "report_id": rec.id,
                "report_type": report_type,
                "export_format": export_format,
                "filters": applied_filters,
                "row_count": len(rows),
                "generated_by_user_id": user.user_id,
                "generated_at": now.isoformat(),
            },
        )
        await db.commit()
        await db.refresh(rec)
        return AdminReportPreviewResponse(
            report=_to_record_item(rec),
            columns=columns,
            rows=rows,
        )

    @classmethod
    def render_csv(
        cls,
        columns: list[str],
        rows: list[dict[str, Any]],
    ) -> bytes:
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\n")
        writer.writerow(columns)
        for row in rows:
            writer.writerow([_neutralize_csv_cell(row.get(col, "")) for col in columns])
        return buf.getvalue().encode("utf-8")

    @classmethod
    def render_pdf(
        cls,
        report: AdminReportRecordItem,
        columns: list[str],
        rows: list[dict[str, Any]],
    ) -> bytes:
        buf = io.BytesIO()
        doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=24, rightMargin=24, topMargin=24, bottomMargin=24)
        styles = getSampleStyleSheet()
        body_style = styles["BodyText"]
        body_style.fontSize = 8
        body_style.leading = 10

        story: list[Any] = [
            Paragraph(f"<b>ConversaBank Masked Admin Report — {report.report_type}</b>", styles["Heading2"]),
            Spacer(1, 6),
            Paragraph(
                f"Report ID: {report.id} | Generated by: {report.generated_by_user_id} ({report.generated_by_role}) | "
                f"Row count: {report.row_count} | Generated at: {report.generated_at.isoformat()}",
                body_style,
            ),
            Paragraph(
                f"Filters: {json.dumps(report.filters, sort_keys=True)} | Notice: Masked data only.",
                body_style,
            ),
            Spacer(1, 10),
        ]

        table_data: list[list[Any]] = [columns]
        for row in rows:
            table_data.append(
                [Paragraph(str(row.get(col, "")).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"), body_style) for col in columns]
            )
        if not rows:
            table_data.append(["No records matched filters"] + [""] * (len(columns) - 1))

        table = Table(table_data, repeatRows=1)
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0b1d33")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, 0), 8),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ]
            )
        )
        story.append(table)
        doc.build(story)
        return buf.getvalue()

    @classmethod
    async def export_report_file(
        cls,
        db: AsyncSession,
        user: AuthenticatedUser,
        *,
        report_type: str,
        export_format: str,
        filters: dict[str, str] | None = None,
    ) -> RenderedReportFile:
        if export_format not in ("csv", "pdf"):
            raise ValidationRuleError("Export format must be 'csv' or 'pdf'.")
        preview = await cls.generate_report(
            db,
            user,
            report_type=report_type,
            export_format=export_format,
            filters=filters,
        )
        stamp = preview.report.generated_at.strftime("%Y%m%dT%H%M%SZ")
        if export_format == "csv":
            content = cls.render_csv(preview.columns, preview.rows)
            media_type = "text/csv; charset=utf-8"
        else:
            content = cls.render_pdf(preview.report, preview.columns, preview.rows)
            media_type = "application/pdf"

        return RenderedReportFile(
            report=preview.report,
            filename=f"masked-{report_type}-{stamp}.{export_format}",
            media_type=media_type,
            content=content,
        )

    @classmethod
    async def list_report_history(
        cls,
        db: AsyncSession,
        user: AuthenticatedUser,
        *,
        report_type: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResult[AdminReportRecordItem]:
        if report_type is not None and report_type not in REPORT_TYPES:
            raise ValidationRuleError(f"Unsupported report_type '{report_type}'.")

        filters: list[Any] = [AdminGeneratedReport.tenant_id == user.tenant_id]
        if report_type:
            filters.append(AdminGeneratedReport.report_type == report_type)

        total = int(
            (await db.execute(select(func.count(AdminGeneratedReport.id)).where(*filters))).scalar() or 0
        )
        rows = (
            await db.execute(
                select(AdminGeneratedReport)
                .where(*filters)
                .order_by(AdminGeneratedReport.generated_at.desc(), AdminGeneratedReport.id.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        ).scalars().all()

        await BankingService.record_audit(
            db,
            user,
            event_type="ADMIN_SETTINGS_REPORTS_HISTORY_VIEW",
            target_resource="admin:settings:reports:history",
            status="SUCCESS",
            details={"report_type": report_type, "page": page, "viewed_at": datetime.now(UTC).isoformat()},
        )
        await db.commit()

        return PaginatedResult[AdminReportRecordItem](
            items=[_to_record_item(r) for r in rows],
            total=total,
            page=page,
            page_size=page_size,
        )
