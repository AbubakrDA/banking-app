# Agent Design Migration — Summary & Verification Status

Repository: `AbubakrDA/banking-app`  
Branch: `reland/agent-design-2026-12-02` (branched from `main` after PR #3 `7e716bd` and PR #4 revert `c41e582`; not yet merged to `main`)  

---

## Phase & Re-land Gate Summary (Phases 0–8, Gates 2–5)

Each phase's evidence folder lives under `engineering/evidence/phase_00/` through `engineering/evidence/phase_08/`.  
Because GitHub Actions CI is `BLOCKED` on account `AbubakrDA`, host-level `gitleaks`/`semgrep`/`pip-audit` scans are `BLOCKED` locally, and live PostgreSQL 16 RLS plus pre-existing debt remain `NOT VERIFIED`, every phase holds an overall status of **`PARTIALLY VERIFIED`**.

| Phase / Gate | Scope | Reland Commit(s) | Overall Status |
|---|---|---|---|
| Phase 00 | Target reference design, baseline, current-state flow | `8825cd9`, `8ee58ba`, `6f2cac8` | `PARTIALLY VERIFIED` |
| Phase 01 | Pre-model PII redaction & authorized detokenisation (`privacy/`) | `c342711`, `794c737` | `PARTIALLY VERIFIED` |
| Phase 02 | Per-request/session token budgets & loop protection (`ai/budget.py`) | `155fafe`, `3e7e832` | `PARTIALLY VERIFIED` |
| Phase 03 | Per-domain tool servers (`accounts`, `transactions`, `credit`) & inventory | `1fac565`, `affc0c6`, `5b9a1b2`, `ad932bf` | `PARTIALLY VERIFIED` |
| Phase 04 | Coordinator & domain sub-agents (`USE_COORDINATOR_AGENT=False` default) | `83aa9f3`, `96f5b7a`, `1cc52c0` | `PARTIALLY VERIFIED` |
| Phase 05 | Hybrid LLM gateway behind `ENABLE_EXTERNAL_LLM=False` | `1b04c96`, `21b3ce0` | `PARTIALLY VERIFIED` |
| Phase 06 | Guardrails: skip-confirmation input block & cross-customer output block | `d2526e9`, `c92b7d2` | `PARTIALLY VERIFIED` |
| Phase 07 | Identifier-only tracing (`NoopTraceExporter`) & 12-case CI eval suite | `9871329`, `fa808cd` | `PARTIALLY VERIFIED` |
| Phase 08 | Edge infrastructure requirements (`edge.md`), Gate A typing & Gate B `B324` | `1733b65`, `ce9fa96`, `b7268f0`, `e9d9ebc`, `c37dae5`, `32a1ff9`, `65fc5d6` | `PARTIALLY VERIFIED` |
| Step 6 Completion Docs | Phase 0–8 completion reports & summary documentation | `a80c9dd`, `b4bf918` | `NOT VERIFIED` |
| Re-land Gate 2 | Mark `VectorEmbedder` `B324` (`usedforsecurity=False`) as needing reviewer acceptance | `a8390db` | `PARTIALLY VERIFIED` |
| Re-land Gate 3 | Configure non-superuser `app_user` & Alembic migrations in PostgreSQL 16 CI | `b401d53` | `NOT VERIFIED` |
| Re-land Gate 4 | Record CI scan `BLOCKED` status & pre-existing Bandit items in `docs/SECURITY.md` | `32eb193` | `PARTIALLY VERIFIED` |
| Re-land Gate 5 | Enforce `mypy --strict` in CI on 3 new packages & mark pre-existing debt `NOT VERIFIED` | `c025e57` | `PARTIALLY VERIFIED` |

*(Note: Pre-reland commits on `banking/agent-design-review-2026-12-01` were cherry-picked onto `reland/agent-design-2026-12-02` after PR #4; historical phase completion reports under `engineering/evidence/phase_00..08/` retain the pre-reland commit references.)*

---

## Verified Controls (`VERIFIED` Locally at `c025e57`)

- **Single-Agent & Safety Defaults Preserved (`96f5b7a`):** `USE_COORDINATOR_AGENT=False`, `ENABLE_EXTERNAL_LLM=False`, `ENABLE_CROSS_BORDER_TRANSFERS=False`, and `ENABLE_SANCTIONS_SCREENING_APPROVED=False` in `backend/app/core/config.py` and `.env.example`, verified by `test_single_agent_path_is_default`.
- **Ruff Lint (`backend/app`):** `0` errors (`python -m ruff check app --statistics`), keeping only the 2 approved `BLE001` boundary suppressions (`app/core/security.py:116`, `app/services/document/scanner.py:69`).
- **Pytest Functional, Security & Eval Suite (`92 passed, 1 skipped`):** Re-verified at `c025e57` with `python -m pytest -q -rs --cov=app --cov-fail-under=74` (`82.61%` total coverage across `3295` statements in `6.91s`), plus `python -m pytest tests/evals/ -v` (`12 passed in 0.53s`).
- **Frontend (`apps/customer` & `apps/staff`):** `npm run typecheck`, `npm test` (`3+3`), and `npm run build` exited `0` (re-verified at `c025e57`).
- **`mypy --strict` for Three New Packages (`c37dae5`, `c025e57`):** **0 errors** across `backend/app/services/privacy`, `backend/app/services/ai`, and `backend/app/services/tools/domains` (`Success: no issues found in 20 source files` under `--explicit-package-bases --follow-imports=silent`).
- **Bandit `B324` Resolution (`32a1ff9`, `a8390db`):** `VectorEmbedder` in `backend/app/services/rag/embedder.py` updated with `usedforsecurity=False` and documented in `docs/SECURITY.md` and `docs/decisions.md`. Re-running `python -m bandit -r app -ll -ii` at `c025e57` reported **0 issues** across `9,761` LOC (`#nosec`: 0).

---

## Open Verification Items (`BLOCKED` / `NOT VERIFIED`)

### `BLOCKED`
1. **GitHub Actions CI (`.github/workflows/ci-security-and-tests.yml`):** `GitHub Actions is currently disabled for your account` (`AbubakrDA`), blocking remote CI runs for live PostgreSQL 16 RLS, `gitleaks`, `semgrep`, `pip-audit`, `trivy`, `npm audit`, and CI `mypy`/`pytest` enforcement.
2. **`gitleaks` locally (`BLOCKED`):** `gitleaks` CLI is not installed on this Windows host (`engineering/evidence/phase_08/security/gitleaks.txt`).
3. **`semgrep` locally (`BLOCKED`):** `semgrep` CLI is not installed / unsupported natively on Windows without WSL (`engineering/evidence/phase_08/security/semgrep.txt`).
4. **`pip-audit` & local Docker/PostgreSQL (`BLOCKED` on this host):** `pip_audit` Python module, `docker`, and `psql` are not installed on this Windows host.

### `NOT VERIFIED`
5. **Live PostgreSQL 16 RLS (`NOT VERIFIED`):** `backend/tests/test_rls_postgres_integration.py` skipped on SQLite (`POSTGRES_TEST_URL` unset); CI execution is `BLOCKED` until GitHub Actions is enabled or run against a local/remote PostgreSQL 16 instance with non-superuser `app_user`.
6. **Completion & Summary Documentation (`NOT VERIFIED`):** `AGENT_DESIGN_SUMMARY.md`, `PHASE_00..08_COMPLETION_REPORT.md`, and re-land documentation updates are documentation-only changes, not executable test/scan verification.
7. **Pre-existing `mypy` & Bandit Low Debt (`NOT VERIFIED` as fixed):**
   - `7` pre-existing out-of-scope `mypy --strict` errors in `app/core/security.py:115`, `app/core/database.py:20-21`, `app/models/conversation.py:38`, `app/models/user.py:20`, `app/models/tenant.py:28`, and `app/models/customer.py:19`, recorded in `docs/conversion/typing-debt.md`.
   - `3` pre-existing Low-severity Bandit string detections in `backend/app/api/v1/endpoints/auth.py:80`, `backend/app/core/config.py:104`, and `backend/scripts/check_env.py:7` (plus `384` `B101: assert_used` across `backend/tests/`), recorded in `docs/SECURITY.md` and `engineering/evidence/phase_08/security/bandit_backend_no_tests.txt`.

---

## Open Bank & Reviewer Decisions (`docs/decisions.md`)

- **`OR-1` (Open):** Branch/ATM/agent-network cash liquidity replenishment targets and SLAs before any solver or domain rules are implemented in `backend/app/services/optimisation/`.
- **`OR-2` (Open):** FX / treasury routing constraints (deferred until CBOS & sanctions decisions are finalized).
- **`LLM-1` (Compliance Open):** Choosing the real external LLM vendor/provider and finalizing its Data Processing Agreement (DPA), residency, and non-retention terms before enabling `ENABLE_EXTERNAL_LLM` (currently `False`, stub only).
- **`VectorEmbedder` `B324` (`Needs Reviewer Acceptance`):** Confirm acceptance of `hashlib.md5(..., usedforsecurity=False)` in `backend/app/services/rag/embedder.py:27,36` rather than re-indexing all persisted embeddings with SHA-256 (`docs/decisions.md` item 9).
