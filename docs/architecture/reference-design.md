# Reference Agent Design

This document defines the target reference architecture for the ConversaBank agent platform. Every phase of work moves the codebase toward this design without weakening any existing security rule, RBAC check, ownership boundary, audit chain, or RLS policy.

## Architecture Flow

```
User (web / mobile)
  -> Ingress: WAF, rate limiting, API gateway with authentication and authorization (infrastructure, not app code)
  -> Session and conversation memory, shared state DB
  -> PII redaction service (anonymise / tokenise before any model call)
  -> Coordinator agent (plans, routes, holds memory)
       -> Domain sub-agents: Accounts, Transactions, Credit Services
            -> Per-domain tool servers (MCP-style), each in front of bank APIs
                 -> Bank internal systems (mock only in this project)
  -> LLM gateway: routes sensitive work to self-hosted models; external models only for sanitised, non-sensitive reasoning, and only when the feature flag is on
  -> Guardrails: input and output checks, token budgets, loop protection
  -> Observability and tracing; evaluation pipeline before deployment
```

## Core Security Invariants

1. **Same Authorization Everywhere:** Every agent and tool call is authorized by the exact same service-layer code (`BankingService` / `require_roles` / `require_surface`) that the REST API uses.
2. **No Direct Database Access from Models:** The LLM never queries SQLAlchemy or raw SQL directly; all data access flows through typed domain tools backed by the service layer.
3. **Authorization in Code, Never in Prompts:** Prompts may request actions, but only the service layer grants or denies access.
4. **No Committed Vendor Keys or Live Bank Endpoints:** External LLMs remain behind `ENABLE_EXTERNAL_LLM` (off by default); cross-border and sanctions flags remain off by default; banking data comes from `MockBankingAPI` only.
5. **PII Redaction Before Model Calls:** Account numbers, card PANs, national IDs, phone numbers, and customer names are tokenised server-side before any model invocation and only detokenised in the response layer for the authorized caller.
