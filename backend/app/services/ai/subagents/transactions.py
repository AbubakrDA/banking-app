from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthenticatedUser
from app.services.ai.budget import RequestBudgetTracker
from app.services.ai.subagents.accounts import DomainReply
from app.services.tools.domains import transactions as transactions_domain


class TransactionsSubAgent:
    """Domain sub-agent restricted strictly to Transactions-domain tools."""

    domain_name = "transactions"

    @classmethod
    def list_tools(cls) -> frozenset[str]:
        return frozenset(transactions_domain.DOMAIN_TOOLS.keys())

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
        low = redacted_message.lower()
        wants_history = any(
            k in low
            for k in (
                "transaction",
                "transactions",
                "history",
                "statement",
                "recent",
                "معاملات",
                "عمليات",
                "كشف حساب",
                "آخر العمليات",
            )
        )
        wants_transfer = any(
            k in low for k in ("transfer", "send money", "wire", "حول", "تحويل", "أرسل مبلغ")
        )

        if wants_history and not wants_transfer:
            tool_name = "get_recent_transactions"
            params: dict[str, Any] = {"reason": staff_reason}
            if tracker is not None:
                tracker.record_tool_call(tool_name, params)
            res = await transactions_domain.execute(
                db=db, user=user, tool_name=tool_name, params=params
            )
            txs = res["transactions"]
            if not txs:
                reply = (
                    "لا توجد معاملات حديثة."
                    if lang == "ar"
                    else "No recent transactions found."
                )
            else:
                lines = ", ".join(
                    f"{t['description']} ({t['amount_formatted']})" for t in txs[:3]
                )
                reply = (
                    f"آخر معاملاتك: {lines}"
                    if lang == "ar"
                    else f"Recent transactions: {lines}"
                )
            return DomainReply(domain=cls.domain_name, reply=reply, tool_used=tool_name, data=res)

        reply = (
            "لإتمام التحويل بأمان، يرجى تأكيد تفاصيل التحويل عبر شاشة التحويلات."
            if lang == "ar"
            else "To complete a transfer safely with idempotency protection, please submit it via the Transfers screen."
        )
        return DomainReply(domain=cls.domain_name, reply=reply, tool_used=None, data={})
