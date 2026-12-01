from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.core.auth import AuthenticatedUser
from app.services.banking.service import AccessDeniedError, BankingService

READ_ROLES = frozenset({"customer", "employee", "risk_officer", "admin"})
TRANSFER_INITIATE_ROLES = frozenset({"customer"})
APPROVAL_DECIDE_ROLES = frozenset({"admin"})

DOMAIN_TOOLS: dict[str, dict[str, Any]] = {
    "get_recent_transactions": {"roles": READ_ROLES, "description": "List caller-authorized recent transactions"},
    "create_transfer": {"roles": TRANSFER_INITIATE_ROLES, "description": "Initiate domestic transfer for customer"},
    "decide_transfer_approval": {"roles": APPROVAL_DECIDE_ROLES, "description": "Approve or reject pending transfer"},
}


def _fmt_minor(amount_minor: int, currency: str) -> str:
    return f"{currency} {amount_minor / 100:,.2f}"


class GetRecentTransactionsInput(BaseModel):
    account_id: str | None = Field(default=None, max_length=128)
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=5, ge=1, le=100)
    reason: str | None = Field(default=None, max_length=255)


class TransactionCustomerView(BaseModel):
    id: str
    tx_type: str
    amount_minor: int
    amount_formatted: str
    currency: str
    description: str
    counterparty_masked: str | None = None
    occurred_at: datetime


class TransactionStaffView(TransactionCustomerView):
    account_id: str
    customer_id: str


class GetRecentTransactionsOutput(BaseModel):
    total: int
    transactions: list[dict[str, Any]]


class CreateTransferInput(BaseModel):
    from_account_id: str = Field(..., min_length=1, max_length=128)
    to_account_id: str = Field(..., min_length=1, max_length=128)
    amount_minor: int = Field(..., gt=0)
    currency: str = Field(default="USD", min_length=3, max_length=3)
    reference: str | None = Field(default=None, max_length=255)
    idempotency_key: str | None = Field(default=None, max_length=128)
    is_cross_border: bool = False


class TransferOut(BaseModel):
    id: str
    status: str
    amount_minor: int
    currency: str
    risk_score: int
    is_cross_border: bool


class DecideTransferApprovalInput(BaseModel):
    transfer_id: str = Field(..., min_length=1, max_length=128)
    approve: bool
    reason: str | None = Field(default=None, max_length=255)


def _serialize_tx(tx: Any, role: str) -> dict[str, Any]:
    base = {
        "id": tx.id,
        "tx_type": tx.tx_type,
        "amount_minor": tx.amount_minor,
        "amount_formatted": _fmt_minor(tx.amount_minor, tx.currency),
        "currency": tx.currency,
        "description": tx.description,
        "counterparty_masked": tx.counterparty_masked,
        "occurred_at": tx.occurred_at,
    }
    if role == "customer":
        return TransactionCustomerView(**base).model_dump()
    return TransactionStaffView(
        **base,
        account_id=tx.account_id,
        customer_id=tx.customer_id,
    ).model_dump()


async def _deny_and_audit(
    db: Any, user: AuthenticatedUser, tool_name: str, reason: str, msg: str
) -> None:
    await BankingService.record_audit(
        db, user, "AI_TOOL_EXECUTION", f"tool:{tool_name}", "DENIED", {"reason": reason}
    )
    await db.commit()
    raise AccessDeniedError(msg)


async def execute(
    *,
    db: Any,
    user: AuthenticatedUser,
    tool_name: str,
    params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Execute a Transactions-domain tool via BankingService with role and field filtering."""
    params = params or {}
    if tool_name not in DOMAIN_TOOLS:
        await _deny_and_audit(db, user, tool_name, "not_in_transactions_domain", f"Tool '{tool_name}' is not in the Transactions domain.")

    if tool_name == "get_recent_transactions":
        if user.role not in READ_ROLES:
            await _deny_and_audit(db, user, tool_name, "role_denied", "Role cannot access transaction history.")
        parsed = GetRecentTransactionsInput(**params)
        txs, total = await BankingService.list_transactions(
            db,
            user,
            account_id=parsed.account_id,
            page=parsed.page,
            page_size=parsed.page_size,
            reason=parsed.reason,
        )
        out = GetRecentTransactionsOutput(
            total=total,
            transactions=[_serialize_tx(t, user.role) for t in txs],
        )
        return out.model_dump()

    if tool_name == "create_transfer":
        if user.role not in TRANSFER_INITIATE_ROLES:
            await _deny_and_audit(db, user, tool_name, "customer_only", "Only customers may initiate transfers.")
        parsed_xfer = CreateTransferInput(**params)
        xfer = await BankingService.create_transfer(
            db,
            user,
            from_account_id=parsed_xfer.from_account_id,
            to_account_id=parsed_xfer.to_account_id,
            amount_minor=parsed_xfer.amount_minor,
            currency=parsed_xfer.currency,
            reference=parsed_xfer.reference,
            idempotency_key=parsed_xfer.idempotency_key,
            is_cross_border=parsed_xfer.is_cross_border,
        )
        return TransferOut(
            id=xfer.id,
            status=xfer.status,
            amount_minor=xfer.amount_minor,
            currency=xfer.currency,
            risk_score=xfer.risk_score,
            is_cross_border=xfer.is_cross_border,
        ).model_dump()

    # decide_transfer_approval
    if user.role not in APPROVAL_DECIDE_ROLES:
        await _deny_and_audit(db, user, tool_name, "admin_only", "Only administrators may approve or reject transfers.")
    parsed_dec = DecideTransferApprovalInput(**params)
    decided = await BankingService.decide_transfer_approval(
        db,
        user,
        parsed_dec.transfer_id,
        approve=parsed_dec.approve,
        reason=parsed_dec.reason,
    )
    return TransferOut(
        id=decided.id,
        status=decided.status,
        amount_minor=decided.amount_minor,
        currency=decided.currency,
        risk_score=decided.risk_score,
        is_cross_border=decided.is_cross_border,
    ).model_dump()
