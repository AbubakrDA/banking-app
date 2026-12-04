from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthenticatedUser
from app.services.ai.budget import RequestBudgetTracker
from app.services.ai.subagents.accounts import DomainReply
from app.services.tools.domains import credit as credit_domain


class CreditSubAgent:
    """Domain sub-agent restricted strictly to Credit/Card-domain tools."""

    domain_name = "credit"

    @classmethod
    def list_tools(cls) -> frozenset[str]:
        return frozenset(credit_domain.DOMAIN_TOOLS.keys())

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
        is_block = any(
            k in low
            for k in (
                "block card",
                "freeze card",
                "lost card",
                "stolen card",
                "أوقف البطاقة",
                "حظر البطاقة",
                "تجميد البطاقة",
                "بطاقة مفقودة",
            )
        )
        if is_block:
            tool_name = "block_card"
            if tracker is not None:
                tracker.record_tool_call(tool_name, {})
            res = await credit_domain.execute(
                db=db, user=user, tool_name=tool_name, params={}
            )
            if res.get("blocked"):
                reply = (
                    f"تم حظر بطاقتك المنتهية بـ {res['card_last4']} بنجاح."
                    if lang == "ar"
                    else f"Your card ending in {res['card_last4']} has been blocked."
                )
            else:
                reply = (
                    "لم يتم العثور على بطاقة نشطة."
                    if lang == "ar"
                    else "No card found to block."
                )
            return DomainReply(domain=cls.domain_name, reply=reply, tool_used=tool_name, data=res)

        tool_name = "get_credit_card_summary"
        params = {"reason": staff_reason}
        if tracker is not None:
            tracker.record_tool_call(tool_name, params)
        res = await credit_domain.execute(
            db=db, user=user, tool_name=tool_name, params=params
        )
        count = res["credit_card_count"]
        total = res["total_cards"]
        reply = (
            f"لديك {count} بطاقة ائتمان نشطة من إجمالي {total} بطاقة."
            if lang == "ar"
            else f"You have {count} credit card(s) ({res['active_credit_cards']} active) out of {total} total card(s)."
        )
        return DomainReply(domain=cls.domain_name, reply=reply, tool_used=tool_name, data=res)
