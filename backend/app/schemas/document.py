from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class DocumentUploadResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    tenant_id: str
    file_name: str
    file_size_bytes: int
    mime_type: str
    status: str
    is_quarantined: bool
    quarantine_reason: str | None = None
    created_at: datetime


class DocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    tenant_id: str
    conversation_id: str | None = None
    customer_id: str | None = None
    file_name: str
    file_size_bytes: int
    mime_type: str
    status: str
    is_quarantined: bool
    quarantine_reason: str | None = None
    extracted_text: str | None = None
    summary: str | None = None
    doc_metadata: dict[str, Any] | None = Field(default_factory=dict)
    download_url: str | None = None
    created_at: datetime


class DocumentListResponse(BaseModel):
    documents: list[DocumentRead]
    total: int
