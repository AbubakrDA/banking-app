from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthenticatedUser
from app.services.ai.budget import RequestBudgetTracker
from app.services.tools.domains import accounts as accounts_domain


@dataclass(frozen=True)
class DomainReply:
    domain: str
    reply: str
    tool_used: str | None
    data: dict[str, Any]


class AccountsSubAgent:
    """Domain sub-agent restricted strictly to Accounts-domain tools."""

    domain_name = "accounts"

    @classmethod
    def list_tools(cls) -> frozenset[str]:
        return frozenset(accounts_domain.DOMAIN_TOOLS.keys())

    @classmethod
    async def handle(
        cls,
        db: AsyncSession,
        user: AuthenticatedUser,
        *,
        redacted_message: str,
        lang: str,
        staff_reason: str | None = None,
        tracker: RequestBudgetTracker | None = None,
    ) -> DomainReply:
        tool_name = "get_balances"
        params = {"reason": staff_reason}
        if tracker is not None:
            tracker.record_tool_call(tool_name, params)
        res = await accounts_domain.execute(
            db=db, user=user, tool_name=tool_name, params=params
        )
        accts = res["accounts"]
        if not accts:
            reply = (
                "لا توجد حسابات مرتبطة بملفك."
                if lang == "ar"
                else "No accounts found for your profile."
            )
        else:
            summary = "; ".join(
                f"{a['account_number_masked']}: {a['balance_formatted']}" for a in accts
            )
            reply = (
                f"أرصدة حساباتك الحالية: {summary}"
                if lang == "ar"
                else f"Your current account balances: {summary}"
            )
        return DomainReply(domain=cls.domain_name, reply=reply, tool_used=tool_name, data=res)
