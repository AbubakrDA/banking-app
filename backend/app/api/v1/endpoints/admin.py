from datetime import datetime
from typing import Annotated

from fastapi import (
    APIRouter,
    Body,
    Depends,
    Header,
    HTTPException,
    Query,
    Request,
    Response,
    status,
)
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import BANKING_ROLES, AuthenticatedUser, require_roles, require_surface
from app.core.config import settings
from app.core.database import get_db
from app.core.mfa import get_mfa_provider
from app.models.user import User
from app.schemas.auth import UserRead
from app.schemas.envelope import APIResponse
from app.services.banking.service import BankingService
from app.services.infrastructure.admin_logs import (
    AdminAuditLogItem,
    AdminLogTrackingService,
    AgentActivityItem,
    LimitChangeItem,
    LogPurgeResponse,
    LogsStepUpResponse,
    PaginatedResult,
    TransferTrackingItem,
    issue_logs_stepup_token,
    verify_logs_stepup_token,
)

router = APIRouter()


class BankingSystemConfigRead(BaseModel):
    environment: str
    high_risk_transfer_minor: int
    llm_provider: str
    roles: list[str]


@router.get("/users", response_model=APIResponse[list[UserRead]])
async def list_admin_users(
    request: Request,
    _surface: Annotated[AuthenticatedUser, Depends(require_surface("staff"))],
    current_user: Annotated[AuthenticatedUser, Depends(require_roles("admin"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> APIResponse[list[UserRead]]:
    res = await db.execute(
        select(User).where(User.tenant_id == current_user.tenant_id)
    )
    users = list(res.scalars().all())
    return APIResponse.ok(
        data=[UserRead.model_validate(u) for u in users],
        request_id=getattr(request.state, "request_id", None),
        tenant_id=current_user.tenant_id,
    )


@router.get("/config", response_model=APIResponse[BankingSystemConfigRead])
async def get_admin_config(
    request: Request,
    _surface: Annotated[AuthenticatedUser, Depends(require_surface("staff"))],
    current_user: Annotated[AuthenticatedUser, Depends(require_roles("admin"))],
) -> APIResponse[BankingSystemConfigRead]:
    return APIResponse.ok(
        data=BankingSystemConfigRead(
            environment=settings.ENVIRONMENT,
            high_risk_transfer_minor=settings.HIGH_RISK_TRANSFER_MINOR,
            llm_provider=settings.LLM_PROVIDER,
            roles=sorted(BANKING_ROLES),
        ),
        request_id=getattr(request.state, "request_id", None),
        tenant_id=current_user.tenant_id,
    )


class LogsStepUpRequest(BaseModel):
    mfa_code: str | None = None


async def _enforce_logs_stepup(
    current_user: AuthenticatedUser,
    db: AsyncSession,
    response: Response,
    x_logs_stepup_token: str | None,
    x_mfa_code: str | None,
) -> None:
    if x_logs_stepup_token and verify_logs_stepup_token(x_logs_stepup_token, current_user):
        response.headers["X-Logs-Stepup-Token"] = issue_logs_stepup_token(current_user)
        return
    if x_mfa_code:
        mfa_ok = await get_mfa_provider(settings).verify(
            user_id=current_user.user_id,
            action="admin_logs_access",
            code=x_mfa_code,
        )
        if mfa_ok:
            response.headers["X-Logs-Stepup-Token"] = issue_logs_stepup_token(current_user)
            return

    await BankingService.record_audit(
        db,
        current_user,
        event_type="ADMIN_LOGS_STEPUP_REQUIRED",
        target_resource="admin:logs:step-up",
        status="DENIED",
        details={"reason": "stepup_missing_or_expired"},
    )
    await db.commit()
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="MFA step-up verification required or logs session expired",
    )


@router.post("/logs/step-up", response_model=APIResponse[LogsStepUpResponse])
async def step_up_logs_session(
    request: Request,
    _surface: Annotated[AuthenticatedUser, Depends(require_surface("staff"))],
    current_user: Annotated[AuthenticatedUser, Depends(require_roles("admin"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    payload: Annotated[LogsStepUpRequest | None, Body()] = None,
    x_mfa_code: Annotated[str | None, Header(alias="X-MFA-Code")] = None,
) -> APIResponse[LogsStepUpResponse]:
    code = x_mfa_code or (payload.mfa_code if payload else None)
    mfa_ok = await get_mfa_provider(settings).verify(
        user_id=current_user.user_id,
        action="admin_logs_access",
        code=code,
    )
    if not mfa_ok:
        await BankingService.record_audit(
            db,
            current_user,
            event_type="ADMIN_LOGS_STEPUP_FAILED",
            target_resource="admin:logs:step-up",
            status="DENIED",
        )
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="MFA step-up verification failed for logs access",
        )

    token = issue_logs_stepup_token(current_user)
    await BankingService.record_audit(
        db,
        current_user,
        event_type="ADMIN_LOGS_STEPUP_SUCCESS",
        target_resource="admin:logs:step-up",
        status="SUCCESS",
        details={"idle_timeout_minutes": settings.LOGS_STEPUP_IDLE_TIMEOUT_MINUTES},
    )
    await db.commit()
    return APIResponse.ok(
        data=LogsStepUpResponse(
            stepup_token=token,
            idle_timeout_minutes=settings.LOGS_STEPUP_IDLE_TIMEOUT_MINUTES,
            expires_in_seconds=settings.LOGS_STEPUP_IDLE_TIMEOUT_MINUTES * 60,
        ),
        request_id=getattr(request.state, "request_id", None),
        tenant_id=current_user.tenant_id,
    )


@router.get("/logs", response_model=APIResponse[PaginatedResult[AdminAuditLogItem]])
async def list_admin_logs(
    request: Request,
    response: Response,
    _surface: Annotated[AuthenticatedUser, Depends(require_surface("staff"))],
    current_user: Annotated[AuthenticatedUser, Depends(require_roles("admin"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    event_type: Annotated[str | None, Query()] = None,
    actor_role: Annotated[str | None, Query()] = None,
    date_from: Annotated[datetime | None, Query()] = None,
    date_to: Annotated[datetime | None, Query()] = None,
    tenant: Annotated[str | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    x_logs_stepup_token: Annotated[str | None, Header(alias="X-Logs-Stepup-Token")] = None,
    x_mfa_code: Annotated[str | None, Header(alias="X-MFA-Code")] = None,
) -> APIResponse[PaginatedResult[AdminAuditLogItem]]:
    await _enforce_logs_stepup(current_user, db, response, x_logs_stepup_token, x_mfa_code)
    if tenant and tenant != current_user.tenant_id:
        await BankingService.record_audit(
            db,
            current_user,
            event_type="ADMIN_LOGS_VIEW",
            target_resource=f"admin:logs:{tenant}",
            status="DENIED",
            details={"reason": "cross_tenant_forbidden"},
        )
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cross-tenant log access is forbidden",
        )

    result = await AdminLogTrackingService.query_audit_logs(
        db,
        current_user,
        event_type=event_type,
        actor_role=actor_role,
        date_from=date_from,
        date_to=date_to,
        page=page,
        page_size=page_size,
    )
    return APIResponse.ok(
        data=result,
        request_id=getattr(request.state, "request_id", None),
        tenant_id=current_user.tenant_id,
    )


@router.get("/transfers/tracking", response_model=APIResponse[PaginatedResult[TransferTrackingItem]])
async def list_transfer_tracking(
    request: Request,
    _surface: Annotated[AuthenticatedUser, Depends(require_surface("staff"))],
    current_user: Annotated[AuthenticatedUser, Depends(require_roles("risk_officer", "admin"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> APIResponse[PaginatedResult[TransferTrackingItem]]:
    result = await AdminLogTrackingService.query_transfer_tracking(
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


@router.get("/agent-activity", response_model=APIResponse[PaginatedResult[AgentActivityItem]])
async def list_agent_activity(
    request: Request,
    response: Response,
    _surface: Annotated[AuthenticatedUser, Depends(require_surface("staff"))],
    current_user: Annotated[AuthenticatedUser, Depends(require_roles("admin"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    tool_name: Annotated[str | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    x_logs_stepup_token: Annotated[str | None, Header(alias="X-Logs-Stepup-Token")] = None,
    x_mfa_code: Annotated[str | None, Header(alias="X-MFA-Code")] = None,
) -> APIResponse[PaginatedResult[AgentActivityItem]]:
    await _enforce_logs_stepup(current_user, db, response, x_logs_stepup_token, x_mfa_code)
    result = await AdminLogTrackingService.query_agent_activity(
        db,
        current_user,
        status_filter=status_filter,
        tool_name=tool_name,
        page=page,
        page_size=page_size,
    )
    return APIResponse.ok(
        data=result,
        request_id=getattr(request.state, "request_id", None),
        tenant_id=current_user.tenant_id,
    )


@router.get("/limit-changes", response_model=APIResponse[PaginatedResult[LimitChangeItem]])
async def list_limit_changes(
    request: Request,
    response: Response,
    _surface: Annotated[AuthenticatedUser, Depends(require_surface("staff"))],
    current_user: Annotated[AuthenticatedUser, Depends(require_roles("admin"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    event_type: Annotated[str | None, Query()] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    x_logs_stepup_token: Annotated[str | None, Header(alias="X-Logs-Stepup-Token")] = None,
    x_mfa_code: Annotated[str | None, Header(alias="X-MFA-Code")] = None,
) -> APIResponse[PaginatedResult[LimitChangeItem]]:
    await _enforce_logs_stepup(current_user, db, response, x_logs_stepup_token, x_mfa_code)
    result = await AdminLogTrackingService.query_limit_changes(
        db,
        current_user,
        event_type=event_type,
        page=page,
        page_size=page_size,
    )
    return APIResponse.ok(
        data=result,
        request_id=getattr(request.state, "request_id", None),
        tenant_id=current_user.tenant_id,
    )


@router.post("/logs/purge", response_model=APIResponse[LogPurgeResponse])
async def purge_expired_logs_endpoint(
    request: Request,
    response: Response,
    _surface: Annotated[AuthenticatedUser, Depends(require_surface("staff"))],
    current_user: Annotated[AuthenticatedUser, Depends(require_roles("admin"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    retention_days: Annotated[int | None, Query(ge=1)] = None,
    x_logs_stepup_token: Annotated[str | None, Header(alias="X-Logs-Stepup-Token")] = None,
    x_mfa_code: Annotated[str | None, Header(alias="X-MFA-Code")] = None,
) -> APIResponse[LogPurgeResponse]:
    await _enforce_logs_stepup(current_user, db, response, x_logs_stepup_token, x_mfa_code)
    result = await AdminLogTrackingService.purge_expired_logs(
        db,
        current_user,
        retention_days=retention_days,
    )
    return APIResponse.ok(
        data=result,
        request_id=getattr(request.state, "request_id", None),
        tenant_id=current_user.tenant_id,
    )
