"""Database models for admin console settings and maker-checker change requests."""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, BigInteger, Boolean, DateTime, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import TenantScopedModel

SETTINGS_SECTIONS = (
    "users",
    "database",
    "deployment",
    "backup",
    "logs",
    "chat_history",
    "reports",
)


class AdminSetting(TenantScopedModel):
    __tablename__ = "admin_settings"
    __table_args__ = (
        UniqueConstraint("tenant_id", "section", "setting_key", name="uq_admin_settings_tenant_section_key"),
    )

    section: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    setting_key: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    value_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    updated_by_user_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    approved_by_user_id: Mapped[str | None] = mapped_column(String(64), nullable=True)


class AdminSettingChange(TenantScopedModel):
    __tablename__ = "admin_setting_changes"

    section: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    setting_key: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    old_value_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    new_value_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(
        String(32),
        default="pending_approval",
        nullable=False,
        index=True,
        comment="pending_approval | approved | rejected",
    )
    reason: Mapped[str | None] = mapped_column(String(512), nullable=True)
    requested_by_user_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    requested_by_role: Mapped[str] = mapped_column(String(32), nullable=False)
    approved_by_user_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    decision_reason: Mapped[str | None] = mapped_column(String(512), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("status", "pending_approval")
        super().__init__(**kwargs)


class AdminUserChangeRequest(TenantScopedModel):
    __tablename__ = "admin_user_change_requests"

    target_user_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    target_email_masked: Mapped[str] = mapped_column(String(255), nullable=False)
    action_type: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        index=True,
        comment="role_change | disable | enable",
    )
    old_role: Mapped[str] = mapped_column(String(32), nullable=False)
    new_role: Mapped[str] = mapped_column(String(32), nullable=False)
    old_is_active: Mapped[bool] = mapped_column(Boolean, nullable=False)
    new_is_active: Mapped[bool] = mapped_column(Boolean, nullable=False)
    status: Mapped[str] = mapped_column(
        String(32),
        default="pending_approval",
        nullable=False,
        index=True,
        comment="pending_approval | approved | rejected",
    )
    reason: Mapped[str | None] = mapped_column(String(512), nullable=True)
    requested_by_user_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    requested_by_role: Mapped[str] = mapped_column(String(32), nullable=False)
    approved_by_user_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    decision_reason: Mapped[str | None] = mapped_column(String(512), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("status", "pending_approval")
        super().__init__(**kwargs)


REPORT_TYPES = ("users", "transactions", "chat_history", "logs")


class AdminGeneratedReport(TenantScopedModel):
    __tablename__ = "admin_generated_reports"

    report_type: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        index=True,
        comment="users | transactions | chat_history | logs",
    )
    export_format: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        comment="json | csv | pdf",
    )
    generated_by_user_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    generated_by_role: Mapped[str] = mapped_column(String(32), nullable=False)
    filters_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class AdminDataCopyRecord(TenantScopedModel):
    __tablename__ = "admin_data_copy_records"

    resource_type: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        index=True,
        comment="database | logs",
    )
    action: Mapped[str] = mapped_column(
        String(16),
        default="copy",
        nullable=False,
        comment="copy | move",
    )
    target_name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    storage_label: Mapped[str] = mapped_column(String(512), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, comment="COMPLETED | DENIED | FAILED")
    is_encrypted: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    sha256_checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    requested_by_user_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
