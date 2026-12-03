"""Admin settings console Phase 2: masked user directory and maker-checker role/disable workflow."""

import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import BANKING_ROLES, AuthenticatedUser
from app.models.admin_settings import AdminUserChangeRequest
from app.models.user import User
from app.services.banking.service import (
    AccessDeniedError,
    BankingService,
    ConflictRuleError,
    ResourceNotFoundError,
    ValidationRuleError,
    mask_email,
)
from app.services.infrastructure.admin_logs import PaginatedResult


class AdminSettingsUserItem(BaseModel):
    id: str
    email_masked: str
    role: str
    status: Literal["active", "disabled"]
    is_active: bool
    last_login_at: datetime | None = None
    created_at: datetime


class AdminUserChangeItem(BaseModel):
    id: str
    target_user_id: str
    target_email_masked: str
    action_type: Literal["role_change", "disable", "enable"] | str
    old_role: str
    new_role: str
    old_is_active: bool
    new_is_active: bool
    status: str
    reason: str | None = None
    requested_by_user_id: str
    requested_by_role: str
    approved_by_user_id: str | None = None
    decision_reason: str | None = None
    decided_at: datetime | None = None
    created_at: datetime


def _to_user_item(user: User) -> AdminSettingsUserItem:
    return AdminSettingsUserItem(
        id=user.id,
        email_masked=mask_email(user.email) or "***",
        role=user.role,
        status="active" if user.is_active else "disabled",
        is_active=user.is_active,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
    )


def _to_change_item(row: AdminUserChangeRequest) -> AdminUserChangeItem:
    return AdminUserChangeItem(
        id=row.id,
        target_user_id=row.target_user_id,
        target_email_masked=row.target_email_masked,
        action_type=row.action_type,
        old_role=row.old_role,
        new_role=row.new_role,
        old_is_active=row.old_is_active,
        new_is_active=row.new_is_active,
        status=row.status,
        reason=row.reason,
        requested_by_user_id=row.requested_by_user_id,
        requested_by_role=row.requested_by_role,
        approved_by_user_id=row.approved_by_user_id,
        decision_reason=row.decision_reason,
        decided_at=row.decided_at,
        created_at=row.created_at,
    )


class AdminSettingsUsersService:
    """Tenant-isolated user directory (masked) and dual-control user lifecycle actions."""

    @classmethod
    async def list_users(
        cls,
        db: AsyncSession,
        user: AuthenticatedUser,
        *,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResult[AdminSettingsUserItem]:
        filters = [User.tenant_id == user.tenant_id]
        total = int((await db.execute(select(func.count(User.id)).where(*filters))).scalar() or 0)
        rows = (
            await db.execute(
                select(User)
                .where(*filters)
                .order_by(User.created_at.asc(), User.id.asc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        ).scalars().all()

        await BankingService.record_audit(
            db,
            user,
            event_type="ADMIN_SETTINGS_USERS_VIEW",
            target_resource="admin:settings:users",
            status="SUCCESS",
            details={
                "page": page,
                "row_count": len(rows),
                "viewed_at": datetime.now(UTC).isoformat(),
            },
        )
        await db.commit()

        return PaginatedResult[AdminSettingsUserItem](
            items=[_to_user_item(u) for u in rows],
            total=total,
            page=page,
            page_size=page_size,
        )

    @classmethod
    async def list_user_changes(
        cls,
        db: AsyncSession,
        user: AuthenticatedUser,
        *,
        status_filter: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResult[AdminUserChangeItem]:
        filters: list[Any] = [AdminUserChangeRequest.tenant_id == user.tenant_id]
        if status_filter:
            filters.append(AdminUserChangeRequest.status == status_filter)

        total = int(
            (await db.execute(select(func.count(AdminUserChangeRequest.id)).where(*filters))).scalar()
            or 0
        )
        rows = (
            await db.execute(
                select(AdminUserChangeRequest)
                .where(*filters)
                .order_by(AdminUserChangeRequest.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        ).scalars().all()

        await BankingService.record_audit(
            db,
            user,
            event_type="ADMIN_USER_CHANGES_VIEW",
            target_resource="admin:settings:users:changes",
            status="SUCCESS",
            details={"status": status_filter, "page": page, "viewed_at": datetime.now(UTC).isoformat()},
        )
        await db.commit()

        return PaginatedResult[AdminUserChangeItem](
            items=[_to_change_item(r) for r in rows],
            total=total,
            page=page,
            page_size=page_size,
        )

    @classmethod
    async def request_user_change(
        cls,
        db: AsyncSession,
        user: AuthenticatedUser,
        *,
        target_user_id: str,
        action_type: str,
        new_role: str | None = None,
        reason: str | None = None,
    ) -> AdminUserChangeItem:
        if action_type not in ("role_change", "disable", "enable"):
            raise ValidationRuleError(f"Invalid user action_type '{action_type}'.")

        target = (
            await db.execute(
                select(User).where(
                    User.id == target_user_id,
                    User.tenant_id == user.tenant_id,
                )
            )
        ).scalar_one_or_none()
        if target is None:
            raise ResourceNotFoundError(f"User '{target_user_id}' not found.")

        old_role = target.role
        old_is_active = target.is_active

        if action_type == "role_change":
            if not new_role or new_role not in BANKING_ROLES:
                allowed = ", ".join(sorted(BANKING_ROLES))
                raise ValidationRuleError(f"Invalid role '{new_role}'. Allowed: {allowed}.")
            if new_role == old_role:
                raise ValidationRuleError(f"User already has role '{new_role}'.")
            resolved_new_role = new_role
            resolved_new_active = old_is_active
        elif action_type == "disable":
            if target.id == user.user_id:
                raise ValidationRuleError("Cannot propose disabling your own admin account.")
            if not old_is_active:
                raise ValidationRuleError("User account is already disabled.")
            resolved_new_role = old_role
            resolved_new_active = False
        else:  # enable
            if old_is_active:
                raise ValidationRuleError("User account is already active.")
            resolved_new_role = old_role
            resolved_new_active = True

        masked = mask_email(target.email) or "***"
        now = datetime.now(UTC)
        change = AdminUserChangeRequest(
            id=str(uuid.uuid4()),
            tenant_id=user.tenant_id,
            target_user_id=target.id,
            target_email_masked=masked,
            action_type=action_type,
            old_role=old_role,
            new_role=resolved_new_role,
            old_is_active=old_is_active,
            new_is_active=resolved_new_active,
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
            event_type="ADMIN_USER_CHANGE_REQUESTED",
            target_resource=f"admin:settings:user:{target.id}",
            status="SUCCESS",
            details={
                "change_id": change.id,
                "action_type": action_type,
                "target_email_masked": masked,
                "old_role": old_role,
                "new_role": resolved_new_role,
                "old_is_active": old_is_active,
                "new_is_active": resolved_new_active,
                "requested_by_user_id": user.user_id,
                "requested_at": now.isoformat(),
            },
        )
        await db.commit()
        await db.refresh(change)
        return _to_change_item(change)

    @classmethod
    async def decide_user_change(
        cls,
        db: AsyncSession,
        user: AuthenticatedUser,
        *,
        change_id: str,
        approve: bool,
        reason: str | None = None,
    ) -> AdminUserChangeItem:
        change = (
            await db.execute(
                select(AdminUserChangeRequest).where(
                    AdminUserChangeRequest.id == change_id,
                    AdminUserChangeRequest.tenant_id == user.tenant_id,
                )
            )
        ).scalar_one_or_none()
        if change is None:
            raise ResourceNotFoundError(f"User change request '{change_id}' not found.")

        if change.status != "pending_approval":
            raise ConflictRuleError(
                f"User change request '{change_id}' is already {change.status}."
            )

        if change.requested_by_user_id == user.user_id:
            await BankingService.record_audit(
                db,
                user,
                event_type="ADMIN_USER_CHANGE_SELF_APPROVAL_DENIED",
                target_resource=f"admin:settings:user:{change.target_user_id}",
                status="DENIED",
                details={
                    "reason": "SELF_APPROVAL_FORBIDDEN",
                    "change_id": change.id,
                    "action_type": change.action_type,
                    "attempted_by_user_id": user.user_id,
                    "attempted_at": datetime.now(UTC).isoformat(),
                },
            )
            await db.commit()
            raise AccessDeniedError(
                "SELF_APPROVAL_FORBIDDEN: Requester cannot approve or reject their own user change request."
            )

        now = datetime.now(UTC)
        clean_reason = reason.strip() if reason and reason.strip() else None
        change.approved_by_user_id = user.user_id
        change.decision_reason = clean_reason
        change.decided_at = now

        if not approve:
            change.status = "rejected"
            await BankingService.record_audit(
                db,
                user,
                event_type="ADMIN_USER_CHANGE_REJECTED",
                target_resource=f"admin:settings:user:{change.target_user_id}",
                status="SUCCESS",
                details={
                    "change_id": change.id,
                    "action_type": change.action_type,
                    "target_email_masked": change.target_email_masked,
                    "requested_by_user_id": change.requested_by_user_id,
                    "approved_by_user_id": user.user_id,
                    "decision_reason": clean_reason,
                    "decided_at": now.isoformat(),
                },
            )
            await db.commit()
            await db.refresh(change)
            return _to_change_item(change)

        target = (
            await db.execute(
                select(User).where(
                    User.id == change.target_user_id,
                    User.tenant_id == user.tenant_id,
                )
            )
        ).scalar_one_or_none()
        if target is None:
            raise ResourceNotFoundError(f"User '{change.target_user_id}' not found.")

        target.role = change.new_role
        target.is_active = change.new_is_active
        change.status = "approved"

        await BankingService.record_audit(
            db,
            user,
            event_type="ADMIN_USER_CHANGE_APPROVED",
            target_resource=f"admin:settings:user:{change.target_user_id}",
            status="SUCCESS",
            details={
                "change_id": change.id,
                "action_type": change.action_type,
                "target_email_masked": change.target_email_masked,
                "old_role": change.old_role,
                "new_role": change.new_role,
                "old_is_active": change.old_is_active,
                "new_is_active": change.new_is_active,
                "requested_by_user_id": change.requested_by_user_id,
                "approved_by_user_id": user.user_id,
                "decision_reason": clean_reason,
                "decided_at": now.isoformat(),
            },
        )
        await db.commit()
        await db.refresh(change)
        return _to_change_item(change)
