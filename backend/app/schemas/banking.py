from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class BankAccountRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    customer_id: str
    account_number_masked: str
    account_type: str
    currency: str
    balance_minor: int
    status: str
    created_at: datetime


class BankTransactionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    account_id: str
    customer_id: str
    tx_type: str
    amount_minor: int
    currency: str
    description: str
    counterparty_masked: str | None = None
    occurred_at: datetime


class PaginatedTransactionsResponse(BaseModel):
    items: list[BankTransactionRead]
    total: int
    page: int
    page_size: int


class TransferCreateRequest(BaseModel):
    from_account_id: str
    to_account_id: str
    amount_minor: int = Field(..., gt=0, description="Transfer amount in integer minor units (must be > 0)")
    currency: str = Field("USD", min_length=3, max_length=3)
    reference: str | None = Field(None, max_length=255)
    idempotency_key: str | None = Field(None, max_length=128)
    is_cross_border: bool = False


class BankTransferRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    from_account_id: str
    to_account_id: str
    customer_id: str
    requested_by_user_id: str
    amount_minor: int
    currency: str
    reference: str | None = None
    status: str
    risk_score: int
    approved_by_user_id: str | None = None
    rejection_reason: str | None = None
    idempotency_key: str | None = None
    is_cross_border: bool = False
    created_at: datetime


class ApprovalDecisionRequest(BaseModel):
    reason: str | None = Field(None, max_length=255)


class BankCardRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    account_id: str
    customer_id: str
    card_last4: str
    card_type: str
    status: str
    created_at: datetime


class CardStatusUpdateRequest(BaseModel):
    status: str = Field(..., pattern="^(active|blocked)$")


class CustomerMaskedRead(BaseModel):
    id: str
    name: str
    email_masked: str | None = None
    national_id_masked: str
    tier: str


class RiskAlertRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    customer_id: str
    account_id: str | None = None
    transfer_id: str | None = None
    severity: str
    risk_score: int
    summary: str
    status: str
    created_at: datetime


class PolicyDocumentCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=255)
    filename: str = Field(..., min_length=2, max_length=255)
    pages: list[str] = Field(..., min_length=1, description="Extracted text per page")


class PolicyDocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    filename: str
    status: str
    uploaded_by_user_id: str
    reviewed_by_user_id: str | None = None
    review_reason: str | None = None
    page_count: int
    created_at: datetime


class PolicyReviewRequest(BaseModel):
    reason: str | None = Field(None, max_length=255)
