# Architecture Decisions

1. **Cross-Customer Resources Return `404` Instead of `403`:**
   Returning `404 Not Found` when a customer requests another customer's account, transaction, or card prevents existence enumeration while still recording a `DENIED` audit log entry.
2. **Staff Access Reason (`X-Access-Reason` or `?reason=`):**
   All staff reads across customer accounts, transactions, transfers, cards, and customer search require a non-empty written reason, which is flagged (`staff_access: true`) in the immutable audit trail.
3. **Money Stored Strictly as Integer Minor Units:**
   All balances, transaction amounts, and transfer amounts use `BigInteger` / `int` minor units (e.g., cents/piastres) to eliminate floating-point rounding drift.
4. **Vendor-Agnostic `LLMProvider` + `StubLLMProvider`:**
   No LLM vendor SDK or API key is embedded. All model calls go through `LLMProvider`, defaulting to `StubLLMProvider`.
5. **Two Separate Frontend Apps (`apps/customer` & `apps/staff`):**
   Customer and staff surfaces are built as separate Vite applications. `apps/staff` never imports any component from `apps/customer`; shared types, API client, and translations live in `packages/shared`.
6. **Mobile Wrapper & Token Storage Choice:**
   `apps/customer` targets responsive web wrapped with Capacitor (`capacitor.config.ts` with `PrivacyScreen`). Access tokens stay in memory only (`packages/shared/src/apiClient.ts`), never written to disk (`localStorage`/`sessionStorage`); native deployments should bind to OS Keychain/Keystore via a Capacitor secure-storage plugin, and `visibilitychange` immediately locks the session and hides balances/transfers.

7. **Operations Research (OR) Module (`backend/app/services/optimisation/`):**
   Pluggable `OptimisationProvider` interface with a zero-dependency deterministic `RuleBasedAllocationBaseline` (integer minor units). Open items awaiting bank confirmation before any solver or domain rules are implemented:
   - *Open Item OR-1:* Branch/ATM/agent-network cash liquidity replenishment targets and SLAs.
   - *Open Item OR-2:* FX / treasury routing constraints (deferred until CBOS & sanctions decisions are finalized).
8. **Hybrid LLM Routing Flag (`ENABLE_EXTERNAL_LLM`, default `False`):**
   Requests containing PII tokens from `RedactionService` are marked sensitive and always routed to the self-hosted provider (`SelfHostedStubProvider`). Non-sensitive, sanitised reasoning requests route to `ExternalStubProvider` only when `ENABLE_EXTERNAL_LLM=True` (default `False`).
   - *Open Item LLM-1 (Compliance Open):* Choosing the real external LLM vendor/provider and finalizing its Data Processing Agreement (DPA), residency, and non-retention terms is a bank/compliance decision, still open. No external vendor SDK or API key is integrated or committed.
9. **Deterministic Non-Security Feature Hashing (`VectorEmbedder`) — *Needs Reviewer Acceptance*:**
   The MD5 calls in `backend/app/services/rag/embedder.py` (lines 27 and 36) use `usedforsecurity=False` because embeddings are persisted in the database, and switching the hash algorithm would change existing vectors and break similarity compatibility with already-indexed chunks.
   - *Reviewer Acceptance Required:* Needs reviewer acceptance that non-security `hashlib.md5(..., usedforsecurity=False)` remains acceptable rather than re-indexing all embeddings with SHA-256.
10. **Log Retention Period (`LOG_RETENTION_DAYS`, default `90` days) — *Needs Owner Confirmation*:**
    Tool execution logs older than `LOG_RETENTION_DAYS` (default `90` days; configurable in environment and `.env.example`) are eligible for audited scheduled purge (`LOG_RETENTION_PURGE`). Immutable hash-chained `audit_logs` records are preserved intact so `/api/v1/audit/verify` remains valid unless an owner-approved archiving policy is defined.
    - *Owner Confirmation Required:* Owner must confirm the `90`-day default retention period (and `LOGS_STEPUP_IDLE_TIMEOUT_MINUTES`, default `5` minutes) before production rollout.
