from typing import Any

from pydantic import BaseModel, Field

from app.core.auth import AuthenticatedUser
from app.services.banking.service import AccessDeniedError, BankingService

ALLOWED_ROLES = frozenset({"customer", "employee", "risk_officer", "admin"})
STAFF_SEARCH_ROLES = frozenset({"employee", "risk_officer", "admin"})

DOMAIN_TOOLS: dict[str, dict[str, Any]] = {
    "get_balances": {"roles": ALLOWED_ROLES, "description": "List caller-authorized account balances"},
    "get_account_detail": {"roles": ALLOWED_ROLES, "description": "Get single account detail with ownership check"},
    "search_customers": {"roles": STAFF_SEARCH_ROLES, "description": "Staff-only masked customer search"},
}


def _fmt_minor(amount_minor: int, currency: str) -> str:
    return f"{currency} {amount_minor / 100:,.2f}"


class GetBalancesInput(BaseModel):
    reason: str | None = Field(default=None, max_length=255)


class AccountCustomerView(BaseModel):
    id: str
    account_number_masked: str
    account_type: str
    currency: str
    balance_minor: int
    balance_formatted: str
    status: str


class AccountStaffView(AccountCustomerView):
    customer_id: str


class GetBalancesOutput(BaseModel):
    accounts: list[dict[str, Any]]


class GetAccountDetailInput(BaseModel):
    account_id: str = Field(..., min_length=1, max_length=128)
    reason: str | None = Field(default=None, max_length=255)


class GetAccountDetailOutput(BaseModel):
    account: dict[str, Any]


class SearchCustomersInput(BaseModel):
    query: str | None = Field(default=None, max_length=100)
    reason: str | None = Field(default=None, max_length=255)


class CustomerMaskedOut(BaseModel):
    id: str
    name: str
    email_masked: str | None
    national_id_masked: str
    tier: str


class SearchCustomersOutput(BaseModel):
    customers: list[dict[str, Any]]


def _serialize_account(acct: Any, role: str) -> dict[str, Any]:
    base = {
        "id": acct.id,
        "account_number_masked": acct.account_number_masked,
        "account_type": acct.account_type,
        "currency": acct.currency,
        "balance_minor": acct.balance_minor,
        "balance_formatted": _fmt_minor(acct.balance_minor, acct.currency),
        "status": acct.status,
    }
    if role == "customer":
        return AccountCustomerView(**base).model_dump()
    return AccountStaffView(**base, customer_id=acct.customer_id).model_dump()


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
    """Execute an Accounts-domain tool via BankingService with role and field filtering."""
    params = params or {}
    if tool_name not in DOMAIN_TOOLS:
        await _deny_and_audit(db, user, tool_name, "not_in_accounts_domain", f"Tool '{tool_name}' is not in the Accounts domain.")

    if tool_name == "get_balances":
        if user.role not in ALLOWED_ROLES:
            await _deny_and_audit(db, user, tool_name, "role_denied", "Role cannot access account balances.")
        parsed = GetBalancesInput(**params)
        accounts = await BankingService.list_accounts(db, user, reason=parsed.reason)
        out = GetBalancesOutput(accounts=[_serialize_account(a, user.role) for a in accounts])
        return out.model_dump()

    if tool_name == "get_account_detail":
        if user.role not in ALLOWED_ROLES:
            await _deny_and_audit(db, user, tool_name, "role_denied", "Role cannot access account detail.")
        parsed_detail = GetAccountDetailInput(**params)
        acct = await BankingService.get_account(db, user, parsed_detail.account_id, reason=parsed_detail.reason)
        out_detail = GetAccountDetailOutput(account=_serialize_account(acct, user.role))
        return out_detail.model_dump()

    # search_customers
    if user.role not in STAFF_SEARCH_ROLES:
        await _deny_and_audit(db, user, tool_name, "staff_only", "Only authorized staff can search customers.")
    parsed_search = SearchCustomersInput(**params)
    customers = await BankingService.search_customers(
        db, user, query=parsed_search.query, reason=parsed_search.reason
    )
    serialized: list[dict[str, Any]] = []
    for c in customers:
        meta = c.profile_metadata or {}
        nid_raw = str(meta.get("national_id_masked") or meta.get("national_id") or "")
        nid_masked = nid_raw if nid_raw.startswith("***") else (f"***-**-{nid_raw[-4:]}" if len(nid_raw) >= 4 else "***-**-0000")
        email_val = c.email
        email_masked: str | None = None
        if email_val and "@" in email_val:
            local, dom = email_val.split("@", 1)
            email_masked = f"{local[:2] if len(local) >= 2 else local[:1]}***@{dom}"
        serialized.append(
            CustomerMaskedOut(
                id=c.id,
                name=c.name,
                email_masked=email_masked,
                national_id_masked=nid_masked,
                tier=c.tier,
            ).model_dump()
        )
    return SearchCustomersOutput(customers=serialized).model_dump()
