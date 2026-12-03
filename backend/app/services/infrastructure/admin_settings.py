"""Admin settings console service with DB persistence and maker-checker workflow."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthenticatedUser
from app.models.admin_settings import SETTINGS_SECTIONS, AdminSetting, AdminSettingChange
from app.models.tenant import DEPLOYMENT_MODES, OrganizationSettings, Tenant
from app.services.banking.service import (
    AccessDeniedError,
    BankingService,
    ConflictRuleError,
    ResourceNotFoundError,
    ValidationRuleError,
)
from app.services.infrastructure.admin_logs import PaginatedResult

SettingValue = bool | int | str


@dataclass(frozen=True)
class SettingDefinition:
    section: str
    setting_key: str
    value_type: Literal["int", "bool", "enum"]
    default_value: SettingValue
    description_en: str
    description_ar: str
    allowed_values: tuple[str, ...] | None = None
    min_value: int | None = None
    max_value: int | None = None


SETTING_DEFINITIONS: dict[tuple[str, str], SettingDefinition] = {
    ("users", "staff_idle_timeout_minutes"): SettingDefinition(
        section="users",
        setting_key="staff_idle_timeout_minutes",
        value_type="int",
        default_value=10,
        description_en="Staff portal inactivity lock timeout (minutes)",
        description_ar="مهلة قفل بوابة الموظفين عند الخمول (بالدقائق)",
        min_value=1,
        max_value=120,
    ),
    ("users", "max_failed_logins"): SettingDefinition(
        section="users",
        setting_key="max_failed_logins",
        value_type="int",
        default_value=5,
        description_en="Maximum failed sign-in attempts before account review",
        description_ar="الحد الأقصى لمحاولات الدخول الفاشلة قبل مراجعة الحساب",
        min_value=3,
        max_value=20,
    ),
    ("database", "query_timeout_seconds"): SettingDefinition(
        section="database",
        setting_key="query_timeout_seconds",
        value_type="int",
        default_value=30,
        description_en="Maximum database query execution timeout (seconds)",
        description_ar="الحد الأقصى لمهلة تنفيذ استعلامات قاعدة البيانات (بالثواني)",
        min_value=5,
        max_value=300,
    ),
    ("database", "connection_pool_size"): SettingDefinition(
        section="database",
        setting_key="connection_pool_size",
        value_type="int",
        default_value=10,
        description_en="Database connection pool size",
        description_ar="حجم مجمع اتصالات قاعدة البيانات",
        min_value=1,
        max_value=100,
    ),
    ("deployment", "deployment_mode"): SettingDefinition(
        section="deployment",
        setting_key="deployment_mode",
        value_type="enum",
        default_value="native",
        description_en="Active deployment topology (local native/docker or cloud stub)",
        description_ar="وضع التشغيل النشط (محلي native/docker أو سحابي تجريبي cloud)",
        allowed_values=tuple(sorted(DEPLOYMENT_MODES)),
    ),
    ("backup", "backup_retention_days"): SettingDefinition(
        section="backup",
        setting_key="backup_retention_days",
        value_type="int",
        default_value=90,
        description_en="Encrypted backup retention window (days)",
        description_ar="مدة الاحتفاظ بالنسخ الاحتياطية المشفرة (بالأيام)",
        min_value=7,
        max_value=3650,
    ),
    ("backup", "backup_schedule_hours"): SettingDefinition(
        section="backup",
        setting_key="backup_schedule_hours",
        value_type="int",
        default_value=24,
        description_en="Automated backup cadence (hours)",
        description_ar="الفاصل الزمني للنسخ الاحتياطي التلقائي (بالساعات)",
        min_value=1,
        max_value=720,
    ),
    ("logs", "log_retention_days"): SettingDefinition(
        section="logs",
        setting_key="log_retention_days",
        value_type="int",
        default_value=90,
        description_en="Encrypted log retention period (days)",
        description_ar="فترة الاحتفاظ بالسجلات المشفرة (بالأيام)",
        min_value=7,
        max_value=3650,
    ),
    ("logs", "logs_stepup_idle_timeout_minutes"): SettingDefinition(
        section="logs",
        setting_key="logs_stepup_idle_timeout_minutes",
        value_type="int",
        default_value=5,
        description_en="Step-up MFA session idle expiry (minutes)",
        description_ar="مهلة انتهاء جلسة التحقق الإضافي عند الخمول (بالدقائق)",
        min_value=1,
        max_value=60,
    ),
    ("chat_history", "chat_metadata_retention_days"): SettingDefinition(
        section="chat_history",
        setting_key="chat_metadata_retention_days",
        value_type="int",
        default_value=90,
        description_en="Chat metadata audit retention window (days)",
        description_ar="فترة الاحتفاظ ببيانات المحادثات الوصفية (بالأيام)",
        min_value=7,
        max_value=3650,
    ),
    ("chat_history", "chat_unmask_reason_min_length"): SettingDefinition(
        section="chat_history",
        setting_key="chat_unmask_reason_min_length",
        value_type="int",
        default_value=10,
        description_en="Minimum stated reason length to view chat message text",
        description_ar="الحد الأدنى لطول السبب المصرح به لعرض نصوص المحادثات",
        min_value=5,
        max_value=200,
    ),
    ("reports", "default_export_format"): SettingDefinition(
        section="reports",
        setting_key="default_export_format",
        value_type="enum",
        default_value="csv",
        description_en="Default masked report export format (csv or pdf)",
        description_ar="صيغة التصدير الافتراضية للتقارير المقنّعة (csv أو pdf)",
        allowed_values=("csv", "pdf"),
    ),
    ("reports", "max_report_rows"): SettingDefinition(
        section="reports",
        setting_key="max_report_rows",
        value_type="int",
        default_value=1000,
        description_en="Maximum rows per masked report export",
        description_ar="الحد الأقصى للصفوف في كل تقرير مقنّع",
        min_value=10,
        max_value=10000,
    ),
}


class AdminSettingItem(BaseModel):
    section: str
    setting_key: str
    value: SettingValue
    default_value: SettingValue
    value_type: Literal["int", "bool", "enum"]
    allowed_values: list[str] | None = None
    min_value: int | None = None
    max_value: int | None = None
    description_en: str
    description_ar: str
    is_default: bool
    updated_by_user_id: str | None = None
    approved_by_user_id: str | None = None
    updated_at: datetime | None = None


class AdminSettingChangeItem(BaseModel):
    id: str
    section: str
    setting_key: str
    old_value: SettingValue
    new_value: SettingValue
    status: str
    reason: str | None = None
    requested_by_user_id: str
    requested_by_role: str
    approved_by_user_id: str | None = None
    decision_reason: str | None = None
    decided_at: datetime | None = None
    created_at: datetime


class AdminSettingsOverview(BaseModel):
    sections: list[str]
    items: list[AdminSettingItem]
    deployment_mode: str
    cloud_notice: str | None = None


def _validate_and_coerce_value(defn: SettingDefinition, raw: Any) -> SettingValue:
    if defn.value_type == "bool":
        if isinstance(raw, bool):
            return raw
        if isinstance(raw, str):
            lowered = raw.strip().lower()
            if lowered in ("true", "1", "yes"):
                return True
            if lowered in ("false", "0", "no"):
                return False
        raise ValidationRuleError(f"Setting '{defn.section}.{defn.setting_key}' requires a boolean value.")

    if defn.value_type == "int":
        if isinstance(raw, bool):
            raise ValidationRuleError(f"Setting '{defn.section}.{defn.setting_key}' requires an integer value.")
        if isinstance(raw, int):
            parsed = raw
        elif isinstance(raw, str) and raw.strip().lstrip("-").isdigit():
            parsed = int(raw.strip())
        else:
            raise ValidationRuleError(f"Setting '{defn.section}.{defn.setting_key}' requires an integer value.")
        if defn.min_value is not None and parsed < defn.min_value:
            raise ValidationRuleError(
                f"Setting '{defn.section}.{defn.setting_key}' must be >= {defn.min_value}."
            )
        if defn.max_value is not None and parsed > defn.max_value:
            raise ValidationRuleError(
                f"Setting '{defn.section}.{defn.setting_key}' must be <= {defn.max_value}."
            )
        return parsed

    # enum
    if not isinstance(raw, str):
        raise ValidationRuleError(f"Setting '{defn.section}.{defn.setting_key}' requires a string option.")
    candidate = raw.strip().lower()
    if defn.allowed_values and candidate not in defn.allowed_values:
        allowed = ", ".join(defn.allowed_values)
        raise ValidationRuleError(
            f"Setting '{defn.section}.{defn.setting_key}' must be one of: {allowed}."
        )
    return candidate


def _extract_json_value(payload: dict[str, Any], fallback: SettingValue) -> SettingValue:
    val = payload.get("value", fallback)
    if isinstance(val, (bool, int, str)):
        return val
    return fallback


def _to_change_item(row: AdminSettingChange) -> AdminSettingChangeItem:
    return AdminSettingChangeItem(
        id=row.id,
        section=row.section,
        setting_key=row.setting_key,
        old_value=_extract_json_value(row.old_value_json, ""),
        new_value=_extract_json_value(row.new_value_json, ""),
        status=row.status,
        reason=row.reason,
        requested_by_user_id=row.requested_by_user_id,
        requested_by_role=row.requested_by_role,
        approved_by_user_id=row.approved_by_user_id,
        decision_reason=row.decision_reason,
        decided_at=row.decided_at,
        created_at=row.created_at,
    )


class AdminSettingsService:
    """Service layer managing admin console settings and maker-checker approvals."""

    @classmethod
    def _get_definition(cls, section: str, setting_key: str) -> SettingDefinition:
        if section not in SETTINGS_SECTIONS:
            raise ValidationRuleError(f"Unknown settings section '{section}'.")
        defn = SETTING_DEFINITIONS.get((section, setting_key))
        if defn is None:
            raise ValidationRuleError(f"Unknown setting '{section}.{setting_key}'.")
        return defn

    @classmethod
    async def _get_effective_deployment_mode(
        cls,
        db: AsyncSession,
        tenant_id: str,
    ) -> tuple[str, OrganizationSettings | None]:
        res = await db.execute(
            select(OrganizationSettings).where(OrganizationSettings.tenant_id == tenant_id)
        )
        org_settings = res.scalar_one_or_none()
        mode = org_settings.deployment_mode if org_settings else "native"
        return mode, org_settings

    @classmethod
    async def get_settings_overview(
        cls,
        db: AsyncSession,
        user: AuthenticatedUser,
        *,
        section: str | None = None,
    ) -> AdminSettingsOverview:
        if section is not None and section not in SETTINGS_SECTIONS:
            raise ValidationRuleError(f"Unknown settings section '{section}'.")

        stored_rows = (
            await db.execute(
                select(AdminSetting).where(AdminSetting.tenant_id == user.tenant_id)
            )
        ).scalars().all()
        by_key: dict[tuple[str, str], AdminSetting] = {
            (row.section, row.setting_key): row for row in stored_rows
        }

        deployment_mode, org_settings = await cls._get_effective_deployment_mode(db, user.tenant_id)
        cloud_notice = (
            "Cloud deployment is not configured yet."
            if deployment_mode == "cloud"
            else None
        )

        items: list[AdminSettingItem] = []
        for key, defn in SETTING_DEFINITIONS.items():
            if section is not None and defn.section != section:
                continue
            row = by_key.get(key)
            if key == ("deployment", "deployment_mode"):
                effective_val: SettingValue = deployment_mode
                is_default = org_settings is None and row is None
            elif row is not None:
                effective_val = _extract_json_value(row.value_json, defn.default_value)
                is_default = False
            else:
                effective_val = defn.default_value
                is_default = True

            items.append(
                AdminSettingItem(
                    section=defn.section,
                    setting_key=defn.setting_key,
                    value=effective_val,
                    default_value=defn.default_value,
                    value_type=defn.value_type,
                    allowed_values=list(defn.allowed_values) if defn.allowed_values else None,
                    min_value=defn.min_value,
                    max_value=defn.max_value,
                    description_en=defn.description_en,
                    description_ar=defn.description_ar,
                    is_default=is_default,
                    updated_by_user_id=row.updated_by_user_id if row else None,
                    approved_by_user_id=row.approved_by_user_id if row else None,
                    updated_at=row.updated_at if row else (org_settings.updated_at if org_settings and key == ("deployment", "deployment_mode") else None),
                )
            )

        await BankingService.record_audit(
            db,
            user,
            event_type="ADMIN_SETTINGS_VIEW",
            target_resource=f"admin:settings:{section or 'all'}",
            status="SUCCESS",
            details={
                "section": section or "all",
                "viewed_at": datetime.now(UTC).isoformat(),
            },
        )
        await db.commit()

        return AdminSettingsOverview(
            sections=list(SETTINGS_SECTIONS),
            items=items,
            deployment_mode=deployment_mode,
            cloud_notice=cloud_notice,
        )

    @classmethod
    async def list_setting_changes(
        cls,
        db: AsyncSession,
        user: AuthenticatedUser,
        *,
        status_filter: str | None = None,
        section: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResult[AdminSettingChangeItem]:
        if section is not None and section not in SETTINGS_SECTIONS:
            raise ValidationRuleError(f"Unknown settings section '{section}'.")

        filters: list[Any] = [AdminSettingChange.tenant_id == user.tenant_id]
        if status_filter:
            filters.append(AdminSettingChange.status == status_filter)
        if section:
            filters.append(AdminSettingChange.section == section)

        total = int(
            (await db.execute(select(func.count(AdminSettingChange.id)).where(*filters))).scalar() or 0
        )
        rows = (
            await db.execute(
                select(AdminSettingChange)
                .where(*filters)
                .order_by(AdminSettingChange.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        ).scalars().all()

        await BankingService.record_audit(
            db,
            user,
            event_type="ADMIN_SETTINGS_CHANGES_VIEW",
            target_resource="admin:settings:changes",
            status="SUCCESS",
            details={
                "status": status_filter,
                "section": section,
                "page": page,
                "viewed_at": datetime.now(UTC).isoformat(),
            },
        )
        await db.commit()

        return PaginatedResult[AdminSettingChangeItem](
            items=[_to_change_item(r) for r in rows],
            total=total,
            page=page,
            page_size=page_size,
        )

    @classmethod
    async def request_setting_change(
        cls,
        db: AsyncSession,
        user: AuthenticatedUser,
        *,
        section: str,
        setting_key: str,
        new_value: Any,
        reason: str | None = None,
    ) -> AdminSettingChangeItem:
        defn = cls._get_definition(section, setting_key)
        coerced_new = _validate_and_coerce_value(defn, new_value)

        if (section, setting_key) == ("deployment", "deployment_mode"):
            old_value: SettingValue
            old_value, _ = await cls._get_effective_deployment_mode(db, user.tenant_id)
        else:
            existing_row = (
                await db.execute(
                    select(AdminSetting).where(
                        AdminSetting.tenant_id == user.tenant_id,
                        AdminSetting.section == section,
                        AdminSetting.setting_key == setting_key,
                    )
                )
            ).scalar_one_or_none()
            old_value = (
                _extract_json_value(existing_row.value_json, defn.default_value)
                if existing_row is not None
                else defn.default_value
            )

        if coerced_new == old_value:
            raise ValidationRuleError("New value matches current setting value; no change required.")

        change = AdminSettingChange(
            id=str(uuid.uuid4()),
            tenant_id=user.tenant_id,
            section=section,
            setting_key=setting_key,
            old_value_json={"value": old_value},
            new_value_json={"value": coerced_new},
            status="pending_approval",
            reason=reason.strip() if reason and reason.strip() else None,
            requested_by_user_id=user.user_id,
            requested_by_role=user.role,
        )
        db.add(change)
        await db.flush()

        await BankingService.record_audit(
            db,
            user,
            event_type="ADMIN_SETTINGS_CHANGE_REQUESTED",
            target_resource=f"admin:settings:{section}:{setting_key}",
            status="SUCCESS",
            details={
                "change_id": change.id,
                "section": section,
                "setting_key": setting_key,
                "old_value": old_value,
                "new_value": coerced_new,
                "requested_by_user_id": user.user_id,
                "requested_at": datetime.now(UTC).isoformat(),
            },
        )
        await db.commit()
        await db.refresh(change)
        return _to_change_item(change)

    @classmethod
    async def decide_setting_change(
        cls,
        db: AsyncSession,
        user: AuthenticatedUser,
        *,
        change_id: str,
        approve: bool,
        reason: str | None = None,
    ) -> AdminSettingChangeItem:
        change = (
            await db.execute(
                select(AdminSettingChange).where(
                    AdminSettingChange.id == change_id,
                    AdminSettingChange.tenant_id == user.tenant_id,
                )
            )
        ).scalar_one_or_none()
        if change is None:
            raise ResourceNotFoundError(f"Settings change request '{change_id}' not found.")

        if change.status != "pending_approval":
            raise ConflictRuleError(
                f"Settings change request '{change_id}' is already {change.status}."
            )

        if change.requested_by_user_id == user.user_id:
            await BankingService.record_audit(
                db,
                user,
                event_type="ADMIN_SETTINGS_SELF_APPROVAL_DENIED",
                target_resource=f"admin:settings:change:{change.id}",
                status="DENIED",
                details={
                    "reason": "SELF_APPROVAL_FORBIDDEN",
                    "section": change.section,
                    "setting_key": change.setting_key,
                    "requested_by_user_id": change.requested_by_user_id,
                    "attempted_by_user_id": user.user_id,
                    "attempted_at": datetime.now(UTC).isoformat(),
                },
            )
            await db.commit()
            raise AccessDeniedError(
                "SELF_APPROVAL_FORBIDDEN: Requester cannot approve or reject their own settings change."
            )

        now = datetime.now(UTC)
        clean_reason = reason.strip() if reason and reason.strip() else None
        change.approved_by_user_id = user.user_id
        change.decision_reason = clean_reason
        change.decided_at = now

        old_val = _extract_json_value(change.old_value_json, "")
        new_val = _extract_json_value(change.new_value_json, "")

        if not approve:
            change.status = "rejected"
            await BankingService.record_audit(
                db,
                user,
                event_type="ADMIN_SETTINGS_CHANGE_REJECTED",
                target_resource=f"admin:settings:{change.section}:{change.setting_key}",
                status="SUCCESS",
                details={
                    "change_id": change.id,
                    "old_value": old_val,
                    "new_value": new_val,
                    "requested_by_user_id": change.requested_by_user_id,
                    "approved_by_user_id": user.user_id,
                    "decision_reason": clean_reason,
                    "decided_at": now.isoformat(),
                },
            )
            await db.commit()
            await db.refresh(change)
            return _to_change_item(change)

        # Approve and persist setting value
        change.status = "approved"
        defn = cls._get_definition(change.section, change.setting_key)
        validated_new = _validate_and_coerce_value(defn, new_val)

        if (change.section, change.setting_key) == ("deployment", "deployment_mode"):
            org_settings = (
                await db.execute(
                    select(OrganizationSettings).where(
                        OrganizationSettings.tenant_id == user.tenant_id
                    )
                )
            ).scalar_one_or_none()
            if org_settings is None:
                tenant = (
                    await db.execute(select(Tenant).where(Tenant.id == user.tenant_id))
                ).scalar_one_or_none()
                org_settings = OrganizationSettings(
                    id=str(uuid.uuid4()),
                    tenant_id=user.tenant_id,
                    company_name=tenant.name if tenant else user.tenant_id,
                    deployment_mode=str(validated_new),
                )
                db.add(org_settings)
            else:
                org_settings.deployment_mode = str(validated_new)

        setting_row = (
            await db.execute(
                select(AdminSetting).where(
                    AdminSetting.tenant_id == user.tenant_id,
                    AdminSetting.section == change.section,
                    AdminSetting.setting_key == change.setting_key,
                )
            )
        ).scalar_one_or_none()
        if setting_row is None:
            setting_row = AdminSetting(
                id=str(uuid.uuid4()),
                tenant_id=user.tenant_id,
                section=change.section,
                setting_key=change.setting_key,
                value_json={"value": validated_new},
                updated_by_user_id=change.requested_by_user_id,
                approved_by_user_id=user.user_id,
            )
            db.add(setting_row)
        else:
            setting_row.value_json = {"value": validated_new}
            setting_row.updated_by_user_id = change.requested_by_user_id
            setting_row.approved_by_user_id = user.user_id

        await BankingService.record_audit(
            db,
            user,
            event_type="ADMIN_SETTINGS_CHANGE_APPROVED",
            target_resource=f"admin:settings:{change.section}:{change.setting_key}",
            status="SUCCESS",
            details={
                "change_id": change.id,
                "section": change.section,
                "setting_key": change.setting_key,
                "old_value": old_val,
                "new_value": validated_new,
                "requested_by_user_id": change.requested_by_user_id,
                "approved_by_user_id": user.user_id,
                "decision_reason": clean_reason,
                "decided_at": now.isoformat(),
            },
        )
        await db.commit()
        await db.refresh(change)
        return _to_change_item(change)
