from typing import Any

from pydantic import BaseModel, Field

from app.core.auth import AuthenticatedUser
from app.services.banking.service import AccessDeniedError, BankingService

READ_ROLES = frozenset({"customer", "employee", "risk_officer", "admin"})
CARD_BLOCK_ROLES = frozenset({"customer"})

DOMAIN_TOOLS: dict[str, dict[str, Any]] = {
    "list_cards": {"roles": READ_ROLES, "description": "List caller-authorized payment and credit cards"},
    "block_card": {"roles": CARD_BLOCK_ROLES, "description": "Block customer payment card"},
    "get_credit_card_summary": {"roles": READ_ROLES, "description": "Summarize credit cards via card service"},
}


class ListCardsInput(BaseModel):
    reason: str | None = Field(default=None, max_length=255)


class CardCustomerView(BaseModel):
    id: str
    card_last4: str
    card_type: str
    status: str


class CardStaffView(CardCustomerView):
    account_id: str
    customer_id: str


class ListCardsOutput(BaseModel):
    cards: list[dict[str, Any]]


class BlockCardInput(BaseModel):
    card_id: str | None = Field(default=None, max_length=128)


class BlockCardOutput(BaseModel):
    blocked: bool
    card_last4: str | None = None
    status: str | None = None
    reason: str | None = None


class CreditSummaryInput(BaseModel):
    reason: str | None = Field(default=None, max_length=255)


class CreditSummaryOutput(BaseModel):
    credit_card_count: int
    active_credit_cards: int
    total_cards: int
    cards: list[dict[str, Any]]


def _serialize_card(card: Any, role: str) -> dict[str, Any]:
    base = {
        "id": card.id,
        "card_last4": card.card_last4,
        "card_type": card.card_type,
        "status": card.status,
    }
    if role == "customer":
        return CardCustomerView(**base).model_dump()
    return CardStaffView(
        **base,
        account_id=card.account_id,
        customer_id=card.customer_id,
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
    """Execute a Credit/Card-domain tool via BankingService with role and field filtering."""
    params = params or {}
    if tool_name not in DOMAIN_TOOLS:
        await _deny_and_audit(db, user, tool_name, "not_in_credit_domain", f"Tool '{tool_name}' is not in the Credit domain.")

    if tool_name == "list_cards":
        if user.role not in READ_ROLES:
            await _deny_and_audit(db, user, tool_name, "role_denied", "Role cannot access card information.")
        parsed = ListCardsInput(**params)
        cards = await BankingService.list_cards(db, user, reason=parsed.reason)
        return ListCardsOutput(cards=[_serialize_card(c, user.role) for c in cards]).model_dump()

    if tool_name == "block_card":
        if user.role not in CARD_BLOCK_ROLES:
            await _deny_and_audit(db, user, tool_name, "customer_only", "Only customers can block their own cards via chat.")
        parsed_block = BlockCardInput(**params)
        cards = await BankingService.list_cards(db, user)
        if not cards:
            return BlockCardOutput(blocked=False, reason="no_cards_found").model_dump()
        target = next((c for c in cards if c.id == parsed_block.card_id), cards[0]) if parsed_block.card_id else cards[0]
        updated = await BankingService.update_card_status(db, user, target.id, "blocked")
        return BlockCardOutput(
            blocked=True,
            card_last4=updated.card_last4,
            status=updated.status,
        ).model_dump()

    # get_credit_card_summary
    if user.role not in READ_ROLES:
        await _deny_and_audit(db, user, tool_name, "role_denied", "Role cannot access credit facility summary.")
    parsed_sum = CreditSummaryInput(**params)
    cards = await BankingService.list_cards(db, user, reason=parsed_sum.reason)
    credit_cards = [c for c in cards if c.card_type == "credit"]
    return CreditSummaryOutput(
        credit_card_count=len(credit_cards),
        active_credit_cards=sum(1 for c in credit_cards if c.status == "active"),
        total_cards=len(cards),
        cards=[_serialize_card(c, user.role) for c in credit_cards],
    ).model_dump()
