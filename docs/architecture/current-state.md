# Current State Architecture (Phase 0 Baseline)

This document traces how a user message currently flows from HTTP ingress to the language model and to the banking service layer, citing exact files and functions inspected at commit `d48d41b`.

## End-to-End Request Flow

1. **HTTP Ingress & Authentication (`backend/app/core/middleware.py`, `backend/app/core/auth.py`, `backend/app/api/v1/endpoints/chat.py`):**
   - `TenantAndLoggingMiddleware.dispatch` (`middleware.py`) attaches `X-Request-ID`, sets a tentative `request.state.tenant_id`, and resets `tenant_context_var` to `None` until JWT verification succeeds.
   - `chat_turn` (`endpoints/chat.py`) enforces:
     - `require_surface("both")` (`auth.py`)
     - `require_roles("customer", "employee", "risk_officer", "admin", "hr", "marketing")` (`auth.py`)
     - `get_staff_access_reason` (`auth.py`) extracting `X-Override-Reason`, `X-Access-Reason`, or `?reason=`.
   - `get_current_user` (`auth.py`) verifies the Bearer JWT via `verify_access_token`, checks membership in `BANKING_ROLES`, and binds `tenant_context_var` from the verified token.

2. **Input Guardrails (`backend/app/services/ai/agent.py`, `backend/app/services/ai/prompt_guard.py`):**
   - `chat_turn` calls `BankingAIAgent.handle_message(db, current_user, payload.message, staff_reason=reason)`.
   - `detect_language` (`services/ai/language.py`) identifies `"en"`, `"ar"`, or `"mixed"`.
   - `PromptGuard.validate_user_input` checks non-blank content, `MAX_MESSAGE_LENGTH = 4000`, `INJECTION_PATTERNS` (EN/AR), and `CROSS_CUSTOMER_PATTERNS` (EN/AR). Blocked inputs log an `AI_CHAT_BLOCKED` audit event (`DENIED`) via `BankingService.record_audit`.

3. **Intent Classification & Routing (`backend/app/services/ai/intent.py`, `agent.py`):**
   - `classify_intent_and_extract` performs rule-based bilingual intent classification (`card_block`, `policy_question`, `transfer`, `balance`, `transactions`, `complaint`, `unknown`) and minor-unit entity extraction.
   - A single monolithic orchestrator (`BankingAIAgent.handle_message`) branches directly on `intent`. There is not yet a coordinator/sub-agent split, per-request token budget, loop guard, or server-side PII tokenisation/redaction service before model calls.

4. **Tool Execution & Bank API Access (`backend/app/services/tools/gateway.py`, `backend/app/services/banking/service.py`, `protocol.py`, `mock_bank.py`):**
   - `BankingToolGateway.execute` (`services/tools/gateway.py`, aliased as `ToolGatewayService`) exposes a flat `REGISTERED_TOOLS` allowlist: `get_balances`, `get_recent_transactions`, `block_card`, `search_approved_policies`.
   - Tool execution enforces role gates in Python (e.g., denying `hr`/`marketing` for `get_balances` and `get_recent_transactions`; restricting `block_card` to `customer`) and delegates to `BankingService` (`list_accounts`, `list_transactions`, `list_cards`, `update_card_status`) or `PolicyRetrievalService.search_approved` (filtering `PolicyDocument.status == "approved"`).
   - `BankingService` calls `MockBankingAPI` (`services/banking/mock_bank.py`, implementing `BankingAPI` in `services/banking/protocol.py`), which queries local SQLAlchemy tables scoped by `tenant_id`. Ownership, staff access reason auditing, high-risk maker-checker gating (`create_transfer`), and SHA-256 audit hash chaining (`EnterpriseAdminService.record_audit_event`) all live in `BankingService`.

5. **Model Call & Memory (`backend/app/services/ai/provider.py`, `backend/app/services/memory/memory_service.py`):**
   - Only `policy_question` currently calls `BankingAIAgent.provider.generate(...)` (`StubLLMProvider.generate` implementing `LLMProvider`).
   - Messages are wrapped using `PromptGuard.build_role_separated_messages` and `PromptGuard.sanitize_untrusted_envelope` (`<customer_message_untrusted>`).
   - `MemoryService` (`services/memory/memory_service.py`) provides `validate_memory_content` and `format_context_envelope` (`<customer_memory_untrusted>`), currently separate from the chat agent loop.

6. **Output Filtering & Audit (`prompt_guard.py`, `agent.py`):**
   - `PromptGuard.filter_output` masks raw 10–16 digit sequences (`[REDACTED_ACCOUNT]`), `XXX-XX-XXXX` IDs (`[REDACTED_ID]`), and prompt markers before returning `BankingChatResponse`.
   - `BankingService.record_audit(..., "AI_CHAT_RESPONSE", "chat:turn", "SUCCESS", ...)` commits the turn to the hash-chained audit log.

## Gaps Against Reference Design

- No pre-model PII tokenisation/redaction service with server-side tenant/session-scoped token store and post-auth detokenisation.
- No per-request / per-session token budgets or repeated tool-call loop protection.
- Flat `BankingToolGateway` rather than isolated per-domain tool servers (`accounts`, `transactions`, `credit`).
- Single `BankingAIAgent` rather than coordinator + domain sub-agents (`accounts`, `transactions`, `credit`).
- Direct `StubLLMProvider` attachment rather than an `LLMGateway` routing sensitive vs. non-sensitive work behind `ENABLE_EXTERNAL_LLM` (default `False`).
- Guardrails lack confirmation-skip blocking and explicit cross-customer output blocking tests; no non-PII tracing exporter or `backend/tests/evals/` evaluation suite.
