from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthenticatedUser, get_staff_access_reason, require_roles, require_surface
from app.core.database import get_db
from app.schemas.banking import BankTransactionRead, PaginatedTransactionsResponse
from app.schemas.envelope import APIResponse
from app.services.banking.service import BankingService

router = APIRouter()


@router.get("", response_model=APIResponse[PaginatedTransactionsResponse])
async def list_transactions(
    request: Request,
    _surface: Annotated[AuthenticatedUser, Depends(require_surface("both"))],
    current_user: Annotated[AuthenticatedUser, Depends(require_roles("customer", "employee", "risk_officer", "admin"))],
    reason: Annotated[str | None, Depends(get_staff_access_reason)],
    db: Annotated[AsyncSession, Depends(get_db)],
    account_id: str | None = None,
    min_amount_minor: Annotated[int | None, Query(ge=0)] = None,
    max_amount_minor: Annotated[int | None, Query(ge=0)] = None,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> APIResponse[PaginatedTransactionsResponse]:
    items, total = await BankingService.list_transactions(
        db,
        current_user,
        account_id=account_id,
        min_amount_minor=min_amount_minor,
        max_amount_minor=max_amount_minor,
        start_date=start_date,
        end_date=end_date,
        page=page,
        page_size=page_size,
        reason=reason,
    )
    await db.commit()
    return APIResponse.ok(
        data=PaginatedTransactionsResponse(
            items=[BankTransactionRead.model_validate(tx) for tx in items],
            total=total,
            page=page,
            page_size=page_size,
        ),
        request_id=getattr(request.state, "request_id", None),
        tenant_id=current_user.tenant_id,
    )
