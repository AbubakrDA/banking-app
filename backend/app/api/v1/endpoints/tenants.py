import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import BANKING_ROLES, AuthenticatedUser, require_roles, require_surface
from app.core.database import get_db
from app.models.tenant import OrganizationSettings, Tenant
from app.schemas.envelope import APIResponse
from app.services.enterprise.admin import EnterpriseAdminService

router = APIRouter()


class TenantContextInfo(BaseModel):
    tenant_id: str
    name: str
    business_mode: str
    status: str


class OrganizationSettingsRead(BaseModel):
    tenant_id: str
    company_name: str
    deployment_mode: Literal["docker", "native", "cloud"]
    cloud_notice: str | None = None


class OrganizationSettingsUpdate(BaseModel):
    deployment_mode: Literal["docker", "native", "cloud"]
    company_name: str | None = None


@router.get("/current", response_model=APIResponse[TenantContextInfo])
async def get_current_tenant(
    request: Request,
    _surface: Annotated[AuthenticatedUser, Depends(require_surface("staff"))],
    current_user: Annotated[AuthenticatedUser, Depends(require_roles("employee", "risk_officer", "admin"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> APIResponse[TenantContextInfo]:
    res = await db.execute(select(Tenant).where(Tenant.id == current_user.tenant_id))
    tenant = res.scalar_one_or_none()
    if tenant is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Tenant not found",
        )

    data = TenantContextInfo(
        tenant_id=tenant.id,
        name=tenant.name,
        business_mode=tenant.business_mode,
        status="active" if tenant.is_active else "inactive",
    )
    return APIResponse.ok(
        data=data,
        request_id=getattr(request.state, "request_id", None),
        tenant_id=tenant.id,
    )


@router.get("/settings", response_model=APIResponse[OrganizationSettingsRead])
async def get_organization_settings(
    request: Request,
    _surface: Annotated[AuthenticatedUser, Depends(require_surface("both"))],
    current_user: Annotated[AuthenticatedUser, Depends(require_roles(*BANKING_ROLES))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> APIResponse[OrganizationSettingsRead]:
    res = await db.execute(
        select(OrganizationSettings).where(OrganizationSettings.tenant_id == current_user.tenant_id)
    )
    org_settings = res.scalar_one_or_none()
    if org_settings is None:
        t_res = await db.execute(select(Tenant).where(Tenant.id == current_user.tenant_id))
        tenant = t_res.scalar_one_or_none()
        company_name = tenant.name if tenant else current_user.tenant_id
        org_settings = OrganizationSettings(
            id=str(uuid.uuid4()),
            tenant_id=current_user.tenant_id,
            company_name=company_name,
            deployment_mode="native",
        )
        db.add(org_settings)
        await db.commit()

    notice = (
        "Cloud deployment is not configured yet."
        if org_settings.deployment_mode == "cloud"
        else None
    )
    return APIResponse.ok(
        data=OrganizationSettingsRead(
            tenant_id=org_settings.tenant_id,
            company_name=org_settings.company_name,
            deployment_mode=org_settings.deployment_mode,  # type: ignore[arg-type]
            cloud_notice=notice,
        ),
        request_id=getattr(request.state, "request_id", None),
        tenant_id=current_user.tenant_id,
    )


@router.patch("/settings", response_model=APIResponse[OrganizationSettingsRead])
async def update_organization_settings(
    payload: OrganizationSettingsUpdate,
    request: Request,
    _surface: Annotated[AuthenticatedUser, Depends(require_surface("staff"))],
    current_user: Annotated[AuthenticatedUser, Depends(require_roles("admin"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> APIResponse[OrganizationSettingsRead]:
    res = await db.execute(
        select(OrganizationSettings).where(OrganizationSettings.tenant_id == current_user.tenant_id)
    )
    org_settings = res.scalar_one_or_none()
    if org_settings is None:
        t_res = await db.execute(select(Tenant).where(Tenant.id == current_user.tenant_id))
        tenant = t_res.scalar_one_or_none()
        org_settings = OrganizationSettings(
            id=str(uuid.uuid4()),
            tenant_id=current_user.tenant_id,
            company_name=payload.company_name or (tenant.name if tenant else current_user.tenant_id),
            deployment_mode=payload.deployment_mode,
        )
        db.add(org_settings)
    else:
        org_settings.deployment_mode = payload.deployment_mode
        if payload.company_name:
            org_settings.company_name = payload.company_name

    await EnterpriseAdminService.record_audit_event(
        tenant_id=current_user.tenant_id,
        actor_id=current_user.user_id,
        actor_email=current_user.email,
        actor_role=current_user.role,
        event_type="ORG_DEPLOYMENT_MODE_UPDATED",
        target_resource=f"tenant:{current_user.tenant_id}:settings",
        status="SUCCESS",
        details={"deployment_mode": payload.deployment_mode},
        db=db,
    )
    await db.commit()

    notice = (
        "Cloud deployment is not configured yet."
        if org_settings.deployment_mode == "cloud"
        else None
    )
    return APIResponse.ok(
        data=OrganizationSettingsRead(
            tenant_id=org_settings.tenant_id,
            company_name=org_settings.company_name,
            deployment_mode=org_settings.deployment_mode,  # type: ignore[arg-type]
            cloud_notice=notice,
        ),
        request_id=getattr(request.state, "request_id", None),
        tenant_id=current_user.tenant_id,
    )
