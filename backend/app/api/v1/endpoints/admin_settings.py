"""Admin settings console API endpoints (admin-only, audited, maker-checker, step-up protected)."""

import json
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
from app.services.infrastructure.admin_settings_backup import (
    AdminBackupItem,
    AdminSettingsBackupService,
    BackupTargetInfo,
)
from app.services.infrastructure.admin_settings_copy import (
    AdminDataCopyItem,
    AdminSettingsCopyService,
    CopyTargetInfo,
)
from app.services.infrastructure.admin_settings_logs_chat import (
    AdminSettingsChatHistoryService,
    AdminSettingsLogViewService,
    ChatHistoryMetadataItem,
    ChatUnmaskedConversationResponse,
    ChatUnmaskStepUpResponse,
    MaskedLogLineItem,
)
from app.services.infrastructure.admin_settings_reports import (
    AdminReportPreviewResponse,
    AdminReportRecordItem,
    AdminSettingsReportsService,
)
from app.services.infrastructure.admin_settings_users import (
    AdminSettingsUserItem,
    AdminSettingsUsersService,
    AdminUserChangeItem,
)

router = APIRouter()


class ProposeSettingChangeRequest(BaseModel):
    section: str
    setting_key: str
    new_value: SettingValue
    reason: str | None = None


class SettingChangeDecisionRequest(BaseModel):
    reason: str | None = None


class ProposeUserChangeRequest(BaseModel):
    target_user_id: str
    action_type: str
    new_role: str | None = None
    reason: str | None = None


class GenerateReportRequest(BaseModel):
    report_type: str
    filters: dict[str, str] | None = None


class RunBackupRequest(BaseModel):
    target_name: str
    encrypt: bool = True
    notes: str | None = None


class ExecuteCopyRequest(BaseModel):
    resource_type: str
    action: str = "copy"
    target_name: str
    destination_path: str | None = None


class ChatUnmaskStepUpRequest(BaseModel):
    mfa_code: str | None = None
    reason: str | None = None


class ChatUnmaskViewRequest(BaseModel):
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


@router.get("/users", response_model=APIResponse[PaginatedResult[AdminSettingsUserItem]])
async def list_settings_users(
    request: Request,
    _surface: Annotated[AuthenticatedUser, Depends(require_surface("staff"))],
    current_user: Annotated[AuthenticatedUser, Depends(require_roles("admin"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> APIResponse[PaginatedResult[AdminSettingsUserItem]]:
    result = await AdminSettingsUsersService.list_users(
        db,
        current_user,
        page=page,
        page_size=page_size,
    )
    return APIResponse.ok(
        data=result,
        request_id=getattr(request.state, "request_id", None),
        tenant_id=current_user.tenant_id,
    )


@router.get("/users/changes", response_model=APIResponse[PaginatedResult[AdminUserChangeItem]])
async def list_settings_user_changes(
    request: Request,
    _surface: Annotated[AuthenticatedUser, Depends(require_surface("staff"))],
    current_user: Annotated[AuthenticatedUser, Depends(require_roles("admin"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> APIResponse[PaginatedResult[AdminUserChangeItem]]:
    result = await AdminSettingsUsersService.list_user_changes(
        db,
        current_user,
        status_filter=status_filter,
        page=page,
        page_size=page_size,
    )
    return APIResponse.ok(
        data=result,
        request_id=getattr(request.state, "request_id", None),
        tenant_id=current_user.tenant_id,
    )


@router.post("/users/changes", response_model=APIResponse[AdminUserChangeItem])
async def propose_settings_user_change(
    payload: ProposeUserChangeRequest,
    request: Request,
    response: Response,
    _surface: Annotated[AuthenticatedUser, Depends(require_surface("staff"))],
    current_user: Annotated[AuthenticatedUser, Depends(require_roles("admin"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    x_logs_stepup_token: Annotated[str | None, Header(alias="X-Logs-Stepup-Token")] = None,
    x_mfa_code: Annotated[str | None, Header(alias="X-MFA-Code")] = None,
) -> APIResponse[AdminUserChangeItem]:
    await enforce_logs_stepup(
        current_user,
        db,
        response,
        x_logs_stepup_token,
        x_mfa_code,
        action="admin_user_change_propose",
        target_resource=f"admin:settings:user:{payload.target_user_id}",
    )
    change = await AdminSettingsUsersService.request_user_change(
        db,
        current_user,
        target_user_id=payload.target_user_id,
        action_type=payload.action_type,
        new_role=payload.new_role,
        reason=payload.reason,
    )
    return APIResponse.ok(
        data=change,
        request_id=getattr(request.state, "request_id", None),
        tenant_id=current_user.tenant_id,
    )


@router.post("/users/changes/{change_id}/approve", response_model=APIResponse[AdminUserChangeItem])
async def approve_settings_user_change(
    change_id: str,
    request: Request,
    response: Response,
    _surface: Annotated[AuthenticatedUser, Depends(require_surface("staff"))],
    current_user: Annotated[AuthenticatedUser, Depends(require_roles("admin"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    payload: SettingChangeDecisionRequest | None = None,
    x_logs_stepup_token: Annotated[str | None, Header(alias="X-Logs-Stepup-Token")] = None,
    x_mfa_code: Annotated[str | None, Header(alias="X-MFA-Code")] = None,
) -> APIResponse[AdminUserChangeItem]:
    await enforce_logs_stepup(
        current_user,
        db,
        response,
        x_logs_stepup_token,
        x_mfa_code,
        action="admin_user_change_approve",
        target_resource=f"admin:settings:users:change:{change_id}",
    )
    change = await AdminSettingsUsersService.decide_user_change(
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


@router.post("/users/changes/{change_id}/reject", response_model=APIResponse[AdminUserChangeItem])
async def reject_settings_user_change(
    change_id: str,
    request: Request,
    response: Response,
    _surface: Annotated[AuthenticatedUser, Depends(require_surface("staff"))],
    current_user: Annotated[AuthenticatedUser, Depends(require_roles("admin"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    payload: SettingChangeDecisionRequest | None = None,
    x_logs_stepup_token: Annotated[str | None, Header(alias="X-Logs-Stepup-Token")] = None,
    x_mfa_code: Annotated[str | None, Header(alias="X-MFA-Code")] = None,
) -> APIResponse[AdminUserChangeItem]:
    await enforce_logs_stepup(
        current_user,
        db,
        response,
        x_logs_stepup_token,
        x_mfa_code,
        action="admin_user_change_reject",
        target_resource=f"admin:settings:users:change:{change_id}",
    )
    change = await AdminSettingsUsersService.decide_user_change(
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


@router.get("/reports/history", response_model=APIResponse[PaginatedResult[AdminReportRecordItem]])
async def list_generated_reports_history(
    request: Request,
    _surface: Annotated[AuthenticatedUser, Depends(require_surface("staff"))],
    current_user: Annotated[AuthenticatedUser, Depends(require_roles("admin"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    report_type: Annotated[str | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> APIResponse[PaginatedResult[AdminReportRecordItem]]:
    result = await AdminSettingsReportsService.list_report_history(
        db,
        current_user,
        report_type=report_type,
        page=page,
        page_size=page_size,
    )
    return APIResponse.ok(
        data=result,
        request_id=getattr(request.state, "request_id", None),
        tenant_id=current_user.tenant_id,
    )


@router.post("/reports/generate", response_model=APIResponse[AdminReportPreviewResponse])
async def generate_masked_report_preview(
    payload: GenerateReportRequest,
    request: Request,
    response: Response,
    _surface: Annotated[AuthenticatedUser, Depends(require_surface("staff"))],
    current_user: Annotated[AuthenticatedUser, Depends(require_roles("admin"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    x_logs_stepup_token: Annotated[str | None, Header(alias="X-Logs-Stepup-Token")] = None,
    x_mfa_code: Annotated[str | None, Header(alias="X-MFA-Code")] = None,
) -> APIResponse[AdminReportPreviewResponse]:
    await enforce_logs_stepup(
        current_user,
        db,
        response,
        x_logs_stepup_token,
        x_mfa_code,
        action="admin_report_generate",
        target_resource=f"admin:settings:reports:{payload.report_type}",
    )
    preview = await AdminSettingsReportsService.generate_report(
        db,
        current_user,
        report_type=payload.report_type,
        export_format="json",
        filters=payload.filters,
    )
    return APIResponse.ok(
        data=preview,
        request_id=getattr(request.state, "request_id", None),
        tenant_id=current_user.tenant_id,
    )


@router.get("/reports/export")
async def export_masked_report_file(
    response: Response,
    _surface: Annotated[AuthenticatedUser, Depends(require_surface("staff"))],
    current_user: Annotated[AuthenticatedUser, Depends(require_roles("admin"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    report_type: Annotated[str, Query()],
    export_format: Annotated[str, Query(alias="format")] = "csv",
    role: Annotated[str | None, Query()] = None,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    tx_type: Annotated[str | None, Query()] = None,
    currency: Annotated[str | None, Query()] = None,
    channel: Annotated[str | None, Query()] = None,
    event_type: Annotated[str | None, Query()] = None,
    actor_role: Annotated[str | None, Query()] = None,
    date_from: Annotated[str | None, Query()] = None,
    date_to: Annotated[str | None, Query()] = None,
    x_logs_stepup_token: Annotated[str | None, Header(alias="X-Logs-Stepup-Token")] = None,
    x_mfa_code: Annotated[str | None, Header(alias="X-MFA-Code")] = None,
) -> Response:
    await enforce_logs_stepup(
        current_user,
        db,
        response,
        x_logs_stepup_token,
        x_mfa_code,
        action="admin_report_export",
        target_resource=f"admin:settings:reports:{report_type}:{export_format}",
    )
    filters = {
        k: v
        for k, v in {
            "role": role,
            "status": status_filter,
            "tx_type": tx_type,
            "currency": currency,
            "channel": channel,
            "event_type": event_type,
            "actor_role": actor_role,
            "date_from": date_from,
            "date_to": date_to,
        }.items()
        if v is not None and v.strip()
    }
    rendered = await AdminSettingsReportsService.export_report_file(
        db,
        current_user,
        report_type=report_type,
        export_format=export_format,
        filters=filters,
    )

    headers = {
        "Content-Disposition": f'attachment; filename="{rendered.filename}"',
        "X-Report-Id": rendered.report.id,
        "X-Report-Generated-By": rendered.report.generated_by_user_id,
        "X-Report-Row-Count": str(rendered.report.row_count),
        "X-Report-Filters": json.dumps(rendered.report.filters, sort_keys=True),
    }
    if "X-Logs-Stepup-Token" in response.headers:
        headers["X-Logs-Stepup-Token"] = response.headers["X-Logs-Stepup-Token"]
    return Response(content=rendered.content, media_type=rendered.media_type, headers=headers)


@router.get("/backup/targets", response_model=APIResponse[list[BackupTargetInfo]])
async def list_configured_backup_targets(
    request: Request,
    _surface: Annotated[AuthenticatedUser, Depends(require_surface("staff"))],
    current_user: Annotated[AuthenticatedUser, Depends(require_roles("admin"))],
) -> APIResponse[list[BackupTargetInfo]]:
    return APIResponse.ok(
        data=AdminSettingsBackupService.list_targets(),
        request_id=getattr(request.state, "request_id", None),
        tenant_id=current_user.tenant_id,
    )


@router.get("/backup/history", response_model=APIResponse[PaginatedResult[AdminBackupItem]])
async def list_backup_history(
    request: Request,
    _surface: Annotated[AuthenticatedUser, Depends(require_surface("staff"))],
    current_user: Annotated[AuthenticatedUser, Depends(require_roles("admin"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> APIResponse[PaginatedResult[AdminBackupItem]]:
    result = await AdminSettingsBackupService.list_backups(
        db,
        current_user,
        page=page,
        page_size=page_size,
    )
    return APIResponse.ok(
        data=result,
        request_id=getattr(request.state, "request_id", None),
        tenant_id=current_user.tenant_id,
    )


@router.post("/backup/run", response_model=APIResponse[AdminBackupItem])
async def run_encrypted_backup_and_restore_test(
    payload: RunBackupRequest,
    request: Request,
    response: Response,
    _surface: Annotated[AuthenticatedUser, Depends(require_surface("staff"))],
    current_user: Annotated[AuthenticatedUser, Depends(require_roles("admin"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    x_logs_stepup_token: Annotated[str | None, Header(alias="X-Logs-Stepup-Token")] = None,
    x_mfa_code: Annotated[str | None, Header(alias="X-MFA-Code")] = None,
) -> APIResponse[AdminBackupItem]:
    await enforce_logs_stepup(
        current_user,
        db,
        response,
        x_logs_stepup_token,
        x_mfa_code,
        action="admin_backup_run",
        target_resource=f"admin:settings:backup:{payload.target_name}",
    )
    item = await AdminSettingsBackupService.run_backup_with_restore_test(
        db,
        current_user,
        target_name=payload.target_name,
        encrypt=payload.encrypt,
        notes=payload.notes,
    )
    return APIResponse.ok(
        data=item,
        request_id=getattr(request.state, "request_id", None),
        tenant_id=current_user.tenant_id,
    )


@router.get("/copy/targets", response_model=APIResponse[list[CopyTargetInfo]])
async def list_configured_copy_targets(
    request: Request,
    _surface: Annotated[AuthenticatedUser, Depends(require_surface("staff"))],
    current_user: Annotated[AuthenticatedUser, Depends(require_roles("admin"))],
    resource_type: Annotated[str | None, Query()] = None,
) -> APIResponse[list[CopyTargetInfo]]:
    return APIResponse.ok(
        data=AdminSettingsCopyService.list_targets(resource_type=resource_type),
        request_id=getattr(request.state, "request_id", None),
        tenant_id=current_user.tenant_id,
    )


@router.get("/copy/history", response_model=APIResponse[PaginatedResult[AdminDataCopyItem]])
async def list_copy_history(
    request: Request,
    _surface: Annotated[AuthenticatedUser, Depends(require_surface("staff"))],
    current_user: Annotated[AuthenticatedUser, Depends(require_roles("admin"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    resource_type: Annotated[str | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> APIResponse[PaginatedResult[AdminDataCopyItem]]:
    result = await AdminSettingsCopyService.list_copy_history(
        db,
        current_user,
        resource_type=resource_type,
        page=page,
        page_size=page_size,
    )
    return APIResponse.ok(
        data=result,
        request_id=getattr(request.state, "request_id", None),
        tenant_id=current_user.tenant_id,
    )


@router.post("/copy/execute", response_model=APIResponse[AdminDataCopyItem])
async def execute_encrypted_copy_or_move(
    payload: ExecuteCopyRequest,
    request: Request,
    response: Response,
    _surface: Annotated[AuthenticatedUser, Depends(require_surface("staff"))],
    current_user: Annotated[AuthenticatedUser, Depends(require_roles("admin"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    x_logs_stepup_token: Annotated[str | None, Header(alias="X-Logs-Stepup-Token")] = None,
    x_mfa_code: Annotated[str | None, Header(alias="X-MFA-Code")] = None,
) -> APIResponse[AdminDataCopyItem]:
    await enforce_logs_stepup(
        current_user,
        db,
        response,
        x_logs_stepup_token,
        x_mfa_code,
        action=f"admin_{payload.resource_type}_{payload.action}",
        target_resource=f"admin:settings:copy:{payload.resource_type}:{payload.target_name}",
    )
    item = await AdminSettingsCopyService.execute_copy_or_move(
        db,
        current_user,
        resource_type=payload.resource_type,
        action=payload.action,
        target_name=payload.target_name,
        destination_path=payload.destination_path,
    )
    return APIResponse.ok(
        data=item,
        request_id=getattr(request.state, "request_id", None),
        tenant_id=current_user.tenant_id,
    )


@router.get("/logs/view", response_model=APIResponse[PaginatedResult[MaskedLogLineItem]])
async def view_masked_log_entries(
    request: Request,
    response: Response,
    _surface: Annotated[AuthenticatedUser, Depends(require_surface("staff"))],
    current_user: Annotated[AuthenticatedUser, Depends(require_roles("admin"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    level: Annotated[str | None, Query()] = None,
    search: Annotated[str | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 20,
    x_logs_stepup_token: Annotated[str | None, Header(alias="X-Logs-Stepup-Token")] = None,
    x_mfa_code: Annotated[str | None, Header(alias="X-MFA-Code")] = None,
) -> APIResponse[PaginatedResult[MaskedLogLineItem]]:
    await enforce_logs_stepup(
        current_user,
        db,
        response,
        x_logs_stepup_token,
        x_mfa_code,
        action="admin_log_file_view",
        target_resource="admin:settings:logs:view",
    )
    result = await AdminSettingsLogViewService.list_masked_log_entries(
        db,
        current_user,
        level=level,
        search=search,
        page=page,
        page_size=page_size,
    )
    return APIResponse.ok(
        data=result,
        request_id=getattr(request.state, "request_id", None),
        tenant_id=current_user.tenant_id,
    )


@router.get("/chat-history", response_model=APIResponse[PaginatedResult[ChatHistoryMetadataItem]])
async def list_chat_history_metadata(
    request: Request,
    _surface: Annotated[AuthenticatedUser, Depends(require_surface("staff"))],
    current_user: Annotated[AuthenticatedUser, Depends(require_roles("admin"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    channel: Annotated[str | None, Query()] = None,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> APIResponse[PaginatedResult[ChatHistoryMetadataItem]]:
    result = await AdminSettingsChatHistoryService.list_chat_metadata(
        db,
        current_user,
        channel=channel,
        status_filter=status_filter,
        page=page,
        page_size=page_size,
    )
    return APIResponse.ok(
        data=result,
        request_id=getattr(request.state, "request_id", None),
        tenant_id=current_user.tenant_id,
    )


@router.post("/chat-history/step-up", response_model=APIResponse[ChatUnmaskStepUpResponse])
async def step_up_chat_history_unmask(
    payload: ChatUnmaskStepUpRequest,
    request: Request,
    _surface: Annotated[AuthenticatedUser, Depends(require_surface("staff"))],
    current_user: Annotated[AuthenticatedUser, Depends(require_roles("admin"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    x_mfa_code: Annotated[str | None, Header(alias="X-MFA-Code")] = None,
) -> APIResponse[ChatUnmaskStepUpResponse]:
    result = await AdminSettingsChatHistoryService.step_up_chat_unmask(
        db,
        current_user,
        mfa_code=x_mfa_code or payload.mfa_code,
        reason=payload.reason,
    )
    return APIResponse.ok(
        data=result,
        request_id=getattr(request.state, "request_id", None),
        tenant_id=current_user.tenant_id,
    )


@router.post(
    "/chat-history/{conversation_id}/unmask",
    response_model=APIResponse[ChatUnmaskedConversationResponse],
)
async def view_unmasked_chat_history(
    conversation_id: str,
    payload: ChatUnmaskViewRequest,
    request: Request,
    _surface: Annotated[AuthenticatedUser, Depends(require_surface("staff"))],
    current_user: Annotated[AuthenticatedUser, Depends(require_roles("admin"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    x_chat_unmask_token: Annotated[str | None, Header(alias="X-Chat-Unmask-Token")] = None,
) -> APIResponse[ChatUnmaskedConversationResponse]:
    result = await AdminSettingsChatHistoryService.view_unmasked_conversation(
        db,
        current_user,
        conversation_id=conversation_id,
        chat_stepup_token=x_chat_unmask_token,
        reason=payload.reason,
    )
    return APIResponse.ok(
        data=result,
        request_id=getattr(request.state, "request_id", None),
        tenant_id=current_user.tenant_id,
    )
