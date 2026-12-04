from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthenticatedUser
from app.services.ai.retrieval import PolicyRetrievalService
from app.services.banking.service import AccessDeniedError, BankingService
from app.services.tools.domains import accounts as accounts_domain
from app.services.tools.domains import credit as credit_domain
from app.services.tools.domains import transactions as transactions_domain


class BankingToolGateway:
    """
    Registered, typed tool gateway routing per-domain calls through Accounts, Transactions, and Credit servers.
    Default-deny for unknown tools; every call routes through BankingService with RBAC, ownership, and audit logging.
    """

    REGISTERED_TOOLS = frozenset({
        *accounts_domain.DOMAIN_TOOLS,
        *transactions_domain.DOMAIN_TOOLS,
        *credit_domain.DOMAIN_TOOLS,
        "search_approved_policies",
    })

    @classmethod
    async def execute(
        cls,
        *,
        tool_name: str,
        db: AsyncSession,
        user: AuthenticatedUser,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        params = params or {}
        if tool_name not in cls.REGISTERED_TOOLS:
            await BankingService.record_audit(
                db, user, "AI_TOOL_EXECUTION", f"tool:{tool_name}", "DENIED", {"reason": "unknown_tool"}
            )
            await db.commit()
            raise AccessDeniedError(f"Tool '{tool_name}' is not registered.")

        if tool_name in accounts_domain.DOMAIN_TOOLS:
            return await accounts_domain.execute(
                db=db, user=user, tool_name=tool_name, params=params
            )

        if tool_name in transactions_domain.DOMAIN_TOOLS:
            return await transactions_domain.execute(
                db=db, user=user, tool_name=tool_name, params=params
            )

        if tool_name in credit_domain.DOMAIN_TOOLS:
            return await credit_domain.execute(
                db=db, user=user, tool_name=tool_name, params=params
            )

        if tool_name == "search_approved_policies":
            query = str(params.get("query", ""))
            citations = await PolicyRetrievalService.search_approved(db, user.tenant_id, query)
            await BankingService.record_audit(
                db, user, "AI_POLICY_RETRIEVAL", "policies:approved", "SUCCESS", {"citation_count": len(citations)}
            )
            await db.commit()
            return {
                "citations": [
                    {
                        "policy_id": c.policy_id,
                        "title": c.title,
                        "page_number": c.page_number,
                        "snippet": c.snippet,
                    }
                    for c in citations
                ]
            }

        raise AccessDeniedError("Unhandled tool")


ToolGatewayService = BankingToolGateway
