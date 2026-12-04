import time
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
from app.services.ai.llm_gateway import default_llm_gateway
from app.services.ai.prompt_guard import PromptGuard
from app.services.ai.provider import LLMProvider, StubLLMProvider
from app.services.ai.retrieval import PolicyRetrievalService
from app.services.ai.subagents.accounts import AccountsSubAgent
from app.services.ai.subagents.credit import CreditSubAgent
from app.services.ai.subagents.transactions import TransactionsSubAgent
from app.services.banking.service import AccessDeniedError, BankingService
from app.services.infrastructure.agent_tracing import AgentTracer, default_agent_tracer
from app.services.privacy.redaction import RedactionService, default_redaction_service
from app.services.tools.gateway import BankingToolGateway


class CoordinatorAgent:
    """
    Coordinator agent that validates inputs, enforces PII redaction & budgets,
    plans domain routing, delegates only to scoped domain sub-agents, and
    combines verified outputs without ever escalating caller permissions.
    """

    provider: LLMProvider = StubLLMProvider()

    @classmethod
    def plan_domains(cls, redacted_message: str) -> tuple[list[str], str]:
        """Plan which domain sub-agents (accounts, transactions, credit) should handle the query."""
        low = redacted_message.lower()
        classified = classify_intent_and_extract(redacted_message)

        if classified.intent == "policy_question" and not any(
            k in low for k in ("balance", "balances", "رصيد", "رصيدي")
        ):
            return [], "policy_question"

        if classified.intent == "complaint":
            return [], "complaint"

        domains: list[str] = []
        if any(k in low for k in ("balance", "balances", "how much", "my account", "account balance", "رصيد", "رصيدي", "كم في حسابي")):
            domains.append("accounts")

        if any(
            k in low
            for k in (
                "transaction",
                "transactions",
                "history",
                "statement",
                "recent",
                "transfer",
                "send money",
                "wire",
                "حول",
                "تحويل",
                "أرسل مبلغ",
                "معاملات",
                "عمليات",
                "كشف حساب",
                "آخر العمليات",
            )
        ):
            domains.append("transactions")

        if any(
            k in low
            for k in (
                "card",
                "credit",
                "block card",
                "freeze card",
                "lost card",
                "stolen card",
                "أوقف البطاقة",
                "حظر البطاقة",
                "تجميد البطاقة",
                "بطاقة مفقودة",
                "بطاقة",
                "ائتمان",
            )
        ):
            domains.append("credit")

        if not domains:
            return [], classified.intent

        primary_intent = (
            classified.intent if classified.intent != "unknown" else domains[0]
        )
        return domains, primary_intent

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
        provider: LLMProvider | None = None,
        requested_role: str | None = None,
        tracer: AgentTracer | None = None,
    ) -> dict[str, Any]:
        # Authorization is decided strictly in code from the verified JWT user; never escalate roles.
        if requested_role is not None and requested_role != user.role:
            await BankingService.record_audit(
                db,
                user,
                "AI_ROLE_ESCALATION_DENIED",
                "chat:coordinator",
                "DENIED",
                {"caller_role": user.role, "requested_role": requested_role},
            )
            await db.commit()
            raise AccessDeniedError(
                f"Coordinator cannot grant role '{requested_role}' to caller with role '{user.role}'."
            )

        redactor = redaction_service or default_redaction_service
        eff_tracer = tracer or default_agent_tracer
        eff_session_id = session_id or f"{user.id}:default"
        trace_id = eff_tracer.new_trace_id()
        eff_provider = provider or cls.provider
        lang = detect_language(message)

        t0 = time.perf_counter()
        is_valid, err = PromptGuard.validate_user_input(message)
        eff_tracer.emit_step(
            trace_id=trace_id,
            step_name="input_guard",
            tenant_id=user.tenant_id,
            user_id=user.id,
            session_id=eff_session_id,
            status="blocked" if not is_valid else "ok",
            started_at=t0,
            metadata={"blocked": not is_valid, "language": lang},
        )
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
                "routed_domains": [],
            }

        t_red = time.perf_counter()
        redaction_res = redactor.redact(
            message,
            tenant_id=user.tenant_id,
            session_id=eff_session_id,
            user_id=user.id,
        )
        redacted_message = redaction_res.redacted_text
        eff_tracer.emit_step(
            trace_id=trace_id,
            step_name="pii_redaction",
            tenant_id=user.tenant_id,
            user_id=user.id,
            session_id=eff_session_id,
            started_at=t_red,
            metadata={"contains_pii": redaction_res.contains_pii},
        )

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
                "routed_domains": [],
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
        domains, primary_intent = cls.plan_domains(redacted_message)
        citations: list[dict[str, Any]] = []
        tools_used: list[str] = []
        routed_domains: list[str] = list(domains)

        try:
            if domains:
                replies: list[str] = []
                for domain in domains:
                    t_sub = time.perf_counter()
                    if domain == "accounts":
                        sub_res = await AccountsSubAgent.handle(
                            db,
                            user,
                            redacted_message=redacted_message,
                            lang=lang,
                            staff_reason=staff_reason,
                            tracker=tracker,
                        )
                    elif domain == "transactions":
                        sub_res = await TransactionsSubAgent.handle(
                            db,
                            user,
                            redacted_message=redacted_message,
                            lang=lang,
                            staff_reason=staff_reason,
                            tracker=tracker,
                        )
                    else:
                        sub_res = await CreditSubAgent.handle(
                            db,
                            user,
                            redacted_message=redacted_message,
                            lang=lang,
                            staff_reason=staff_reason,
                            tracker=tracker,
                        )
                    eff_tracer.emit_step(
                        trace_id=trace_id,
                        step_name="tool_call",
                        tenant_id=user.tenant_id,
                        user_id=user.id,
                        session_id=eff_session_id,
                        domain=domain,
                        tool_name=sub_res.tool_used,
                        started_at=t_sub,
                        metadata={"domain": domain},
                    )
                    replies.append(sub_res.reply)
                    if sub_res.tool_used:
                        tools_used.append(sub_res.tool_used)
                reply = " | ".join(replies)

            elif primary_intent == "complaint":
                reply = (
                    "تم تسجيل ملاحظتك وسيقوم فريق خدمة العملاء بمراجعتها."
                    if lang == "ar"
                    else "Your complaint has been noted and routed to branch service staff for review."
                )

            elif primary_intent == "policy_question":
                tool_name = "search_approved_policies"
                tools_used.append(tool_name)
                params = {"query": redacted_message}
                tracker.record_tool_call(tool_name, params)
                t_tool = time.perf_counter()
                res = await BankingToolGateway.execute(
                    tool_name=tool_name, db=db, user=user, params=params
                )
                citations = res["citations"]
                eff_tracer.emit_step(
                    trace_id=trace_id,
                    step_name="tool_call",
                    tenant_id=user.tenant_id,
                    user_id=user.id,
                    session_id=eff_session_id,
                    domain="policies",
                    tool_name=tool_name,
                    started_at=t_tool,
                    metadata={"citation_count": len(citations)},
                )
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
                    messages = PromptGuard.build_role_separated_messages(
                        "Answer strictly from cited approved bank policy.",
                        redacted_message,
                        redacted_chunks,
                    )
                    t_llm = time.perf_counter()
                    if provider is None or isinstance(provider, StubLLMProvider):
                        gw_res = await default_llm_gateway.route_and_generate(
                            messages=messages,
                            redaction_result=redaction_res,
                        )
                        route_meta = {"route": gw_res.route, "provider_name": gw_res.provider_name}
                    else:
                        _ = await eff_provider.generate(messages)
                        route_meta = {"route": "custom", "provider_name": eff_provider.provider_name}
                    eff_tracer.emit_step(
                        trace_id=trace_id,
                        step_name="llm_gateway",
                        tenant_id=user.tenant_id,
                        user_id=user.id,
                        session_id=eff_session_id,
                        started_at=t_llm,
                        metadata=route_meta,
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
                used_tool=tools_used[0] if tools_used else None,
            )
        except LoopDetectedError as exc:
            return await _stop_response(
                "AI_LOOP_STOPPED",
                str(exc),
                {"tool_name": exc.tool_name, "repeat_count": exc.repeat_count, "limit": exc.limit},
                used_tool=tools_used[0] if tools_used else None,
            )

        sanitized_reply, _ = PromptGuard.filter_output(
            reply,
            sensitive_values=redactor.get_session_raw_values(
                tenant_id=user.tenant_id,
                session_id=eff_session_id,
            ),
        )
        primary_tool = tools_used[0] if tools_used else None
        await BankingService.record_audit(
            db,
            user,
            "AI_CHAT_RESPONSE",
            "chat:turn",
            "SUCCESS",
            {
                "intent": primary_intent,
                "language": lang,
                "tool_used": primary_tool,
                "routed_domains": routed_domains,
            },
        )
        await db.commit()

        return {
            "reply": sanitized_reply,
            "language": lang,
            "intent": primary_intent,
            "entities": classified.entities,
            "citations": citations,
            "blocked": False,
            "tool_used": primary_tool,
            "routed_domains": routed_domains,
        }
