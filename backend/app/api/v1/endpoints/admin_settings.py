"""Admin settings console API endpoints (admin-only, audited, maker-checker, step-up protected)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthenticatedUser, require_roles, require_surface
from app.core.database import get_db
from app.schemas.envelope import APIResponse
from app.services.infrastructure.admin_logs import PaginatedResult, enforce_logs_stepup
from app.services.infrastructure.admin_settings import (
    AdminSettingChangeItem,
    AdminSettingsOverview,
    AdminSettingsService,
    SettingValue,
)

router = APIRouter()


class ProposeSettingChangeRequest(BaseModel):
    section: str
    setting_key: str
    new_value: SettingValue
    reason: str | None = None


class SettingChangeDecisionRequest(BaseModel):
    reason: str | None = None


@router.get("", response_model=APIResponse[AdminSettingsOverview])
async def get_admin_settings(
    request: Request,
    _surface: Annotated[AuthenticatedUser, Depends(require_surface("staff"))],
    current_user: Annotated[AuthenticatedUser, Depends(require_roles("admin"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    section: Annotated[str | None, Query()] = None,
) -> APIResponse[AdminSettingsOverview]:
    overview = await AdminSettingsService.get_settings_overview(
        db,
        current_user,
        section=section,
    )
    return APIResponse.ok(
        data=overview,
        request_id=getattr(request.state, "request_id", None),
        tenant_id=current_user.tenant_id,
    )


@router.get("/changes", response_model=APIResponse[PaginatedResult[AdminSettingChangeItem]])
async def list_setting_changes(
    request: Request,
    _surface: Annotated[AuthenticatedUser, Depends(require_surface("staff"))],
    current_user: Annotated[AuthenticatedUser, Depends(require_roles("admin"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    section: Annotated[str | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> APIResponse[PaginatedResult[AdminSettingChangeItem]]:
    result = await AdminSettingsService.list_setting_changes(
        db,
        current_user,
        status_filter=status_filter,
        section=section,
        page=page,
        page_size=page_size,
    )
    return APIResponse.ok(
        data=result,
        request_id=getattr(request.state, "request_id", None),
        tenant_id=current_user.tenant_id,
    )


@router.post("/changes", response_model=APIResponse[AdminSettingChangeItem])
async def propose_setting_change(
    payload: ProposeSettingChangeRequest,
    request: Request,
    response: Response,
    _surface: Annotated[AuthenticatedUser, Depends(require_surface("staff"))],
    current_user: Annotated[AuthenticatedUser, Depends(require_roles("admin"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    x_logs_stepup_token: Annotated[str | None, Header(alias="X-Logs-Stepup-Token")] = None,
    x_mfa_code: Annotated[str | None, Header(alias="X-MFA-Code")] = None,
) -> APIResponse[AdminSettingChangeItem]:
    await enforce_logs_stepup(
        current_user,
        db,
        response,
        x_logs_stepup_token,
        x_mfa_code,
        action="admin_settings_change",
        target_resource=f"admin:settings:{payload.section}:{payload.setting_key}",
    )
    change = await AdminSettingsService.request_setting_change(
        db,
        current_user,
        section=payload.section,
        setting_key=payload.setting_key,
        new_value=payload.new_value,
        reason=payload.reason,
    )
    return APIResponse.ok(
        data=change,
        request_id=getattr(request.state, "request_id", None),
        tenant_id=current_user.tenant_id,
    )


@router.post("/changes/{change_id}/approve", response_model=APIResponse[AdminSettingChangeItem])
async def approve_setting_change(
    change_id: str,
    request: Request,
    response: Response,
    _surface: Annotated[AuthenticatedUser, Depends(require_surface("staff"))],
    current_user: Annotated[AuthenticatedUser, Depends(require_roles("admin"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    payload: SettingChangeDecisionRequest | None = None,
    x_logs_stepup_token: Annotated[str | None, Header(alias="X-Logs-Stepup-Token")] = None,
    x_mfa_code: Annotated[str | None, Header(alias="X-MFA-Code")] = None,
) -> APIResponse[AdminSettingChangeItem]:
    await enforce_logs_stepup(
        current_user,
        db,
        response,
        x_logs_stepup_token,
        x_mfa_code,
        action="admin_settings_approve",
        target_resource=f"admin:settings:change:{change_id}",
    )
    change = await AdminSettingsService.decide_setting_change(
        db,
        current_user,
        change_id=change_id,
        approve=True,
        reason=payload.reason if payload else None,
    )
    return APIResponse.ok(
        data=change,
        request_id=getattr(request.state, "request_id", None),
        tenant_id=current_user.tenant_id,
    )


@router.post("/changes/{change_id}/reject", response_model=APIResponse[AdminSettingChangeItem])
async def reject_setting_change(
    change_id: str,
    request: Request,
    response: Response,
    _surface: Annotated[AuthenticatedUser, Depends(require_surface("staff"))],
    current_user: Annotated[AuthenticatedUser, Depends(require_roles("admin"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    payload: SettingChangeDecisionRequest | None = None,
    x_logs_stepup_token: Annotated[str | None, Header(alias="X-Logs-Stepup-Token")] = None,
    x_mfa_code: Annotated[str | None, Header(alias="X-MFA-Code")] = None,
) -> APIResponse[AdminSettingChangeItem]:
    await enforce_logs_stepup(
        current_user,
        db,
        response,
        x_logs_stepup_token,
        x_mfa_code,
        action="admin_settings_reject",
        target_resource=f"admin:settings:change:{change_id}",
    )
    change = await AdminSettingsService.decide_setting_change(
        db,
        current_user,
        change_id=change_id,
        approve=False,
        reason=payload.reason if payload else None,
    )
    return APIResponse.ok(
        data=change,
        request_id=getattr(request.state, "request_id", None),
        tenant_id=current_user.tenant_id,
    )
