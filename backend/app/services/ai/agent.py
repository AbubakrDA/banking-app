import json
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import AuthenticatedUser
from app.core.config import settings
from app.services.ai.budget import (
    BudgetExceededError,
    LoopDetectedError,
    RequestBudgetTracker,
    default_session_budget_ledger,
)
from app.services.ai.intent import classify_intent_and_extract
from app.services.ai.language import detect_language
from app.services.ai.prompt_guard import PromptGuard
from app.services.ai.provider import LLMProvider, StubLLMProvider
from app.services.ai.retrieval import PolicyRetrievalService
from app.services.banking.service import BankingService
from app.services.privacy.redaction import RedactionService, default_redaction_service
from app.services.tools.gateway import BankingToolGateway


class BankingAIAgent:
    """Bilingual (AR/EN/Mixed) Banking AI orchestrator using typed tools & approved policy RAG."""

    provider: LLMProvider = StubLLMProvider()

    @classmethod
    async def handle_message(
        cls,
        db: AsyncSession,
        user: AuthenticatedUser,
        message: str,
        *,
        staff_reason: str | None = None,
        session_id: str | None = None,
        redaction_service: RedactionService | None = None,
    ) -> dict[str, Any]:
        if settings.USE_COORDINATOR_AGENT:
            from app.services.ai.coordinator import CoordinatorAgent

            return await CoordinatorAgent.handle_message(
                db,
                user,
                message,
                staff_reason=staff_reason,
                session_id=session_id,
                redaction_service=redaction_service,
                provider=cls.provider,
            )
        return await cls._handle_single_agent(
            db,
            user,
            message,
            staff_reason=staff_reason,
            session_id=session_id,
            redaction_service=redaction_service,
        )

    @classmethod
    async def _handle_single_agent(
        cls,
        db: AsyncSession,
        user: AuthenticatedUser,
        message: str,
        *,
        staff_reason: str | None = None,
        session_id: str | None = None,
        redaction_service: RedactionService | None = None,
    ) -> dict[str, Any]:
        redactor = redaction_service or default_redaction_service
        eff_session_id = session_id or f"{user.id}:default"
        lang = detect_language(message)
        is_valid, err = PromptGuard.validate_user_input(message)
        if not is_valid:
            await BankingService.record_audit(
                db, user, "AI_CHAT_BLOCKED", "chat:guard", "DENIED", {"reason": err}
            )
            await db.commit()
            reply = (
                "تم رفض الطلب لاعتبارات أمنية أو لانتهاك سياسة الوصول."
                if lang == "ar"
                else (err or "Request blocked by security guardrails.")
            )
            return {
                "reply": reply,
                "language": lang,
                "intent": "blocked",
                "entities": {},
                "citations": [],
                "blocked": True,
                "tool_used": None,
            }

        redaction_res = redactor.redact(
            message,
            tenant_id=user.tenant_id,
            session_id=eff_session_id,
            user_id=user.id,
        )
        redacted_message = redaction_res.redacted_text

        tracker = RequestBudgetTracker(
            tenant_id=user.tenant_id,
            session_id=eff_session_id,
            max_request_tokens=settings.AGENT_MAX_TOKENS_PER_REQUEST,
            max_session_tokens=settings.AGENT_MAX_TOKENS_PER_SESSION,
            max_identical_tool_calls=settings.AGENT_MAX_IDENTICAL_TOOL_CALLS,
            ledger=default_session_budget_ledger,
        )

        async def _stop_response(
            event_type: str, reason_msg: str, details: dict[str, Any], used_tool: str | None = None
        ) -> dict[str, Any]:
            await BankingService.record_audit(
                db, user, event_type, "chat:budget_guard", "DENIED", details
            )
            await db.commit()
            return {
                "reply": reason_msg,
                "language": lang,
                "intent": "stopped",
                "entities": {},
                "citations": [],
                "blocked": True,
                "tool_used": used_tool,
            }

        try:
            tracker.consume_text(redacted_message)
        except BudgetExceededError as exc:
            return await _stop_response(
                "AI_BUDGET_STOPPED",
                str(exc),
                {"scope": exc.scope, "used": exc.used, "limit": exc.limit},
            )

        classified = classify_intent_and_extract(redacted_message)
        intent = classified.intent
        citations: list[dict[str, Any]] = []
        tool_used: str | None = None

        try:
            if intent == "balance":
                tool_used = "get_balances"
                params = {"reason": staff_reason}
                tracker.record_tool_call(tool_used, params)
                res = await BankingToolGateway.execute(
                    tool_name=tool_used, db=db, user=user, params=params
                )
                accts = res["accounts"]
                if not accts:
                    reply = "لا توجد حسابات مرتبطة بملفك." if lang == "ar" else "No accounts found for your profile."
                else:
                    summary = "; ".join(f"{a['account_number_masked']}: {a['balance_formatted']}" for a in accts)
                    reply = (
                        f"أرصدة حساباتك الحالية: {summary}"
                        if lang == "ar"
                        else f"Your current account balances: {summary}"
                    )

            elif intent == "transactions":
                tool_used = "get_recent_transactions"
                params = {"reason": staff_reason}
                tracker.record_tool_call(tool_used, params)
                res = await BankingToolGateway.execute(
                    tool_name=tool_used, db=db, user=user, params=params
                )
                txs = res["transactions"]
                if not txs:
                    reply = "لا توجد معاملات حديثة." if lang == "ar" else "No recent transactions found."
                else:
                    lines = ", ".join(f"{t['description']} ({t['amount_formatted']})" for t in txs[:3])
                    reply = (
                        f"آخر معاملاتك: {lines}"
                        if lang == "ar"
                        else f"Recent transactions: {lines}"
                    )

            elif intent == "card_block":
                tool_used = "block_card"
                tracker.record_tool_call(tool_used, {})
                res = await BankingToolGateway.execute(tool_name=tool_used, db=db, user=user)
                if res.get("blocked"):
                    reply = (
                        f"تم حظر بطاقتك المنتهية بـ {res['card_last4']} بنجاح."
                        if lang == "ar"
                        else f"Your card ending in {res['card_last4']} has been blocked."
                    )
                else:
                    reply = "لم يتم العثور على بطاقة نشطة." if lang == "ar" else "No card found to block."

            elif intent == "transfer":
                reply = (
                    "لإتمام التحويل بأمان، يرجى تأكيد تفاصيل التحويل عبر شاشة التحويلات."
                    if lang == "ar"
                    else "To complete a transfer safely with idempotency protection, please submit it via the Transfers screen."
                )

            elif intent == "complaint":
                reply = (
                    "تم تسجيل ملاحظتك وسيقوم فريق خدمة العملاء بمراجعتها."
                    if lang == "ar"
                    else "Your complaint has been noted and routed to branch service staff for review."
                )

            elif intent == "policy_question":
                tool_used = "search_approved_policies"
                params = {"query": redacted_message}
                tracker.record_tool_call(tool_used, params)
                res = await BankingToolGateway.execute(
                    tool_name=tool_used, db=db, user=user, params=params
                )
                citations = res["citations"]
                if not citations:
                    reply = PolicyRetrievalService.abstention_for_language(lang)
                else:
                    top = citations[0]
                    redacted_chunks = [
                        redactor.redact(
                            c["snippet"],
                            tenant_id=user.tenant_id,
                            session_id=eff_session_id,
                            user_id=user.id,
                        ).redacted_text
                        for c in citations
                    ]
                    _ = await cls.provider.generate(
                        PromptGuard.build_role_separated_messages(
                            "Answer strictly from cited approved bank policy.",
                            redacted_message,
                            redacted_chunks,
                        )
                    )
                    cite_tag = f"[{top['title']} — p.{top['page_number']}]"
                    reply = (
                        f"وفقاً للسياسة المعتمدة {cite_tag}: {top['snippet']}"
                        if lang == "ar"
                        else f"Per approved policy {cite_tag}: {top['snippet']}"
                    )

            else:
                reply = PolicyRetrievalService.abstention_for_language(lang)

            tracker.consume_text(reply)
        except BudgetExceededError as exc:
            return await _stop_response(
                "AI_BUDGET_STOPPED",
                str(exc),
                {"scope": exc.scope, "used": exc.used, "limit": exc.limit},
                used_tool=tool_used,
            )
        except LoopDetectedError as exc:
            return await _stop_response(
                "AI_LOOP_STOPPED",
                str(exc),
                {"tool_name": exc.tool_name, "repeat_count": exc.repeat_count, "limit": exc.limit},
                used_tool=tool_used,
            )

        sanitized_reply, _ = PromptGuard.filter_output(
            reply,
            sensitive_values=redactor.get_session_raw_values(
                tenant_id=user.tenant_id,
                session_id=eff_session_id,
            ),
        )
        await BankingService.record_audit(
            db, user, "AI_CHAT_RESPONSE", "chat:turn", "SUCCESS", {"intent": intent, "language": lang, "tool_used": tool_used}
        )
        await db.commit()

        return {
            "reply": sanitized_reply,
            "language": lang,
            "intent": intent,
            "entities": classified.entities,
            "citations": citations,
            "blocked": False,
            "tool_used": tool_used,
        }

    @classmethod
    async def execute_tool_sequence(
        cls,
        db: AsyncSession,
        user: AuthenticatedUser,
        steps: list[tuple[str, dict[str, Any]]],
        *,
        session_id: str | None = None,
        max_identical_calls: int | None = None,
        max_request_tokens: int | None = None,
        max_session_tokens: int | None = None,
    ) -> dict[str, Any]:
        """Execute a bounded multi-step tool sequence with token-budget and loop protection."""
        eff_session_id = session_id or f"{user.id}:sequence"
        tracker = RequestBudgetTracker(
            tenant_id=user.tenant_id,
            session_id=eff_session_id,
            max_request_tokens=max_request_tokens or settings.AGENT_MAX_TOKENS_PER_REQUEST,
            max_session_tokens=max_session_tokens or settings.AGENT_MAX_TOKENS_PER_SESSION,
            max_identical_tool_calls=max_identical_calls or settings.AGENT_MAX_IDENTICAL_TOOL_CALLS,
            ledger=default_session_budget_ledger,
        )
        results: list[dict[str, Any]] = []
        for tool_name, params in steps:
            try:
                tracker.record_tool_call(tool_name, params)
                out = await BankingToolGateway.execute(
                    tool_name=tool_name, db=db, user=user, params=params
                )
                tracker.consume_text(json.dumps(out, default=str))
                results.append({"tool": tool_name, "result": out})
            except LoopDetectedError as exc:
                await BankingService.record_audit(
                    db,
                    user,
                    "AI_LOOP_STOPPED",
                    f"tool:{tool_name}",
                    "DENIED",
                    {"repeat_count": exc.repeat_count, "limit": exc.limit},
                )
                await db.commit()
                return {
                    "stopped": True,
                    "stop_reason": "loop_protection",
                    "message": str(exc),
                    "results": results,
                }
            except BudgetExceededError as exc:
                await BankingService.record_audit(
                    db,
                    user,
                    "AI_BUDGET_STOPPED",
                    f"tool:{tool_name}",
                    "DENIED",
                    {"scope": exc.scope, "used": exc.used, "limit": exc.limit},
                )
                await db.commit()
                return {
                    "stopped": True,
                    "stop_reason": "token_budget",
                    "message": str(exc),
                    "results": results,
                }
        return {
            "stopped": False,
            "stop_reason": None,
            "message": "Completed",
            "results": results,
        }
