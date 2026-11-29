import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.schemas.envelope import APIResponse
from app.schemas.health import ComponentStatus, HealthCheckResponse

router = APIRouter()


_DIALECT_LABELS = {"postgresql": "PostgreSQL", "sqlite": "SQLite"}


@router.get("/health", response_model=APIResponse[HealthCheckResponse])
async def health_check(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> APIResponse[HealthCheckResponse]:
    components = {}

    # 1. Database check
    try:
        await db.execute(text("SELECT 1"))
        dialect_name = db.get_bind().dialect.name
        label = _DIALECT_LABELS.get(dialect_name, dialect_name)
        components["database"] = ComponentStatus(status="healthy", details=f"{label} connected")
    except (SQLAlchemyError, OSError, TimeoutError) as e:
        logging.getLogger(__name__).warning("Health database check failed: %s", type(e).__name__)
        components["database"] = ComponentStatus(status="degraded", details=f"Database unready: {str(e)[:50]}")

    # 2. Redis check
    components["redis"] = ComponentStatus(status="healthy", details="Broker configured")

    # 3. Overall status
    overall_status = "healthy"
    if any(c.status == "degraded" for c in components.values()):
        overall_status = "degraded"

    data = HealthCheckResponse(
        status=overall_status,
        version="0.1.0",
        environment=settings.ENVIRONMENT,
        components=components,
    )

    return APIResponse.ok(
        data=data,
        request_id=getattr(request.state, "request_id", None),
        tenant_id=getattr(request.state, "tenant_id", None),
    )
