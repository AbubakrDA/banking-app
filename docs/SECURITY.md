# Security Posture & Verification Status

## Verification Matrix

| Control | Status | Notes |
|---|---|---|
| JWT validation (`alg`, `typ`, `iss`, `aud`, expiry) | `VERIFIED` | Tested in `backend/tests/test_auth_security.py` |
| Authenticated `/api/v1/tenants/current` from JWT + DB | `VERIFIED` | Tested in `backend/tests/test_tenant_and_route_audit.py` and `test_health.py` |
| Route surface & role declaration audit (`test_every_api_route_declares_surface_and_roles`) | `VERIFIED` | Tested in `backend/tests/test_tenant_and_route_audit.py`; inventory in `docs/conversion/route-audit.md` |
| Account ownership, `404` cross-customer isolation, `X-Override-Reason` audit | `VERIFIED` | Tested in `backend/tests/test_ownership.py` |
| Default-deny RBAC & surface isolation (`customer` / `staff` / `both`) | `VERIFIED` | Tested in `backend/tests/test_banking_rbac_matrix.py` |
| Department isolation (`hr` / `marketing` blocked from balances & transactions) | `VERIFIED` | Tested in `backend/tests/test_banking_rbac_matrix.py`, `test_requirements_coverage.py`, `test_banking_ai.py` |
| Pluggable `MFAProvider` hook on login & high-risk transfers | `VERIFIED` | Tested in `backend/tests/test_requirements_coverage.py` (`test_req_C6_mfa_hook_login_and_high_risk_actions`) |
| Tamper-evident SHA-256 audit hash chain & `/audit/verify` | `VERIFIED` | Tested in `backend/tests/test_banking_rbac_matrix.py` |
| Bilingual prompt-injection guard, PII masking, approved-only RAG | `VERIFIED` | Tested in `backend/tests/test_banking_ai.py` |
| Transfer `Idempotency-Key`, cross-border & S5 sanctions feature flags | `VERIFIED` | Tested in `backend/tests/test_banking_rbac_matrix.py` and `test_requirements_coverage.py` |
| In-memory frontend token store (no `localStorage`/`sessionStorage`) | `VERIFIED` | Implemented in `packages/shared/src/apiClient.ts` |
| Live PostgreSQL Row-Level Security (RLS) isolation as `app_user` | `NOT VERIFIED` | `BLOCKED` in CI (`GitHub Actions is currently disabled for your account`); skipped locally on SQLite (`POSTGRES_TEST_URL` unset) |
| Gitleaks secret scan (`ci-security-and-tests.yml`) | `NOT VERIFIED` | `BLOCKED` in CI (`GitHub Actions is currently disabled for your account`); `gitleaks` CLI not installed on Windows host |
| Semgrep SAST (`ci-security-and-tests.yml`) | `NOT VERIFIED` | `BLOCKED` in CI (`GitHub Actions is currently disabled for your account`); `semgrep` CLI not installed on Windows host |
| Bandit SAST (`bandit -r backend -x backend/tests,backend/.venv -ll -ii`) | `VERIFIED` | `0` High / `0` Medium findings across `11,071` LOC (`#nosec`: `0`); `0` findings in added agent-design modules |
| Keycloak RS256 JWKS validation | `UNVERIFIED` | Requires live Keycloak JWKS endpoint |
| ClamAV malware scanning in live deployment | `UNVERIFIED` | Disabled by default (`CLAMAV_ENABLED=False`); requires live `clamd` |
| Native mobile secure-enclave plugin binding | `NOT BUILT` | Web/Capacitor privacy shield & background lock implemented; native OS plugin requires mobile build |

## Open Pre-Existing Items (Bandit Low-Severity)

- `backend/app/api/v1/endpoints/auth.py:80` (`B106`): `token_type="Bearer"` (OAuth2 token type string, not a credential).
- `backend/app/core/config.py:104` (`B105`): production validator comparison against default placeholder `SECRET_KEY`.
- `backend/scripts/check_env.py:7` (`B105`): `DEFAULT_DEV_SECRET` comparison constant used to reject default secrets in production checks.

## Open Security Tickets

- **`SEC-AUDIT-01` (`Mitigated — Admin Only` — `backend/app/api/v1/endpoints/audit.py` `GET /api/v1/audit`):** `GET /api/v1/audit` (`list_audit_logs`) returns raw, unredacted `details` and `target_resource` fields. As of `security/log-access-2026-12-03`, `GET /api/v1/audit` is restricted strictly to `admin` (`risk_officer` removed -> `403`), matching `GET /api/v1/admin/logs`. Staff dashboards continue to use `GET /api/v1/admin/logs` (PII-redacted via `RedactionService`, omitting `actor_email`, encrypted at rest, and gated behind MFA step-up).

## Triage Decisions

- **Non-Security Feature Hashing in RAG (`backend/app/services/rag/embedder.py` lines 27 & 36):** `VectorEmbedder.embed_text` uses `hashlib.md5(..., usedforsecurity=False)` solely as a deterministic projection bucket index and sign for 384-dimensional lexical-semantic embeddings (not for cryptographic integrity, passwords, tokens, or security decisions). Marking `usedforsecurity=False` avoids invalidating already-persisted chunk embeddings while eliminating the Bandit `B324` finding without `# nosec`.
