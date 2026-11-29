from datetime import UTC, datetime
from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class ErrorDetail(BaseModel):
    code: str = Field(description="Machine-readable error code")
    message: str = Field(description="Human-readable error explanation")
    details: dict[str, Any] | None = Field(default=None, description="Validation field errors or context")


class ResponseMeta(BaseModel):
    timestamp: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
    request_id: str | None = None
    tenant_id: str | None = None
    version: str = "v1"


class PaginationMeta(BaseModel):
    total_count: int
    page: int
    page_size: int
    total_pages: int
    has_next: bool
    has_prev: bool


class APIResponse(BaseModel, Generic[T]):
    success: bool = True
    data: T | None = None
    error: ErrorDetail | None = None
    meta: ResponseMeta = Field(default_factory=ResponseMeta)
    pagination: PaginationMeta | None = None

    @classmethod
    def ok(
        cls,
        data: T,
        request_id: str | None = None,
        tenant_id: str | None = None,
        pagination: PaginationMeta | None = None,
    ) -> "APIResponse[T]":
        return cls(
            success=True,
            data=data,
            meta=ResponseMeta(request_id=request_id, tenant_id=tenant_id),
            pagination=pagination,
        )

    @classmethod
    def fail(
        cls,
        code: str,
        message: str,
        details: dict[str, Any] | None = None,
        request_id: str | None = None,
        tenant_id: str | None = None,
    ) -> "APIResponse[None]":
        return cls(
            success=False,
            data=None,
            error=ErrorDetail(code=code, message=message, details=details),
            meta=ResponseMeta(request_id=request_id, tenant_id=tenant_id),
        )
