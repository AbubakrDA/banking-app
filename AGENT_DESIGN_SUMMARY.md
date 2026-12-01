# Agent Design Migration — Summary & Verification Status

Repository: `AbubakrDA/banking-app`  
Branch: `banking/agent-design-review-2026-12-01` (from `banking/browser-check-2026-11-29` @ `d48d41b`, not merged to `main`)  

---

## Phase Completion Summary (Phases 0–8)

Each phase's evidence folder lives under `engineering/evidence/phase_00/` through `engineering/evidence/phase_08/`.  
Because host-level `gitleaks`/`semgrep` scans are `BLOCKED` locally and live PostgreSQL 16 RLS plus pre-existing debt remain `NOT VERIFIED`, every phase holds an overall status of **`PARTIALLY VERIFIED`**.

| Phase | Scope | Key Commit(s) | Overall Status |
|---|---|---|---|
| Phase 00 | Target reference design, baseline, current-state flow | `0c076c4`, `d9bd743`, `a338542` | `PARTIALLY VERIFIED` |
| Phase 01 | Pre-model PII redaction & authorized detokenisation (`privacy/`) | `cf51ea9`, `373d29f` | `PARTIALLY VERIFIED` |
| Phase 02 | Per-request/session token budgets & loop protection (`ai/budget.py`) | `ce92e11`, `4dea1a7` | `PARTIALLY VERIFIED` |
| Phase 03 | Per-domain tool servers (`accounts`, `transactions`, `credit`) & inventory | `3d3655b`, `e0edd31`, `ff80829`, `5df9794` | `PARTIALLY VERIFIED` |
| Phase 04 | Coordinator & domain sub-agents (`USE_COORDINATOR_AGENT=False` default) | `d3eacc4`, `ad6c646`, `919bff2` | `PARTIALLY VERIFIED` |
| Phase 05 | Hybrid LLM gateway behind `ENABLE_EXTERNAL_LLM=False` | `493c1d9`, `ffc7de2` | `PARTIALLY VERIFIED` |
| Phase 06 | Guardrails: skip-confirmation input block & cross-customer output block | `5b09ced`, `200029c` | `PARTIALLY VERIFIED` |
| Phase 07 | Identifier-only tracing (`NoopTraceExporter`) & 12-case CI eval suite | `cf33286`, `9397853` | `PARTIALLY VERIFIED` |
| Phase 08 | Edge infrastructure requirements (`edge.md`), Gate A typing & Gate B `B324` | `647b506`, `a7725a6`, `1fdfa90`, `9df902a`, `1ae7f90`, `d89fecb`, `4a2fe74` | `PARTIALLY VERIFIED` |
| Step 6 Completion Docs | Phase 0–8 completion reports & summary documentation (`61da217`) | `61da217` | `NOT VERIFIED` |

---

## Verified Controls (`VERIFIED`)

- **Single-Agent Default Preserved (`ad6c646`):** `USE_COORDINATOR_AGENT` defaults to `False` in `backend/app/core/config.py` and `.env.example`, verified by `test_single_agent_path_is_default`.
- **Ruff Lint (`backend/app`):** `0` errors (`python -m ruff check app --statistics`), keeping only the 2 approved `BLE001` boundary suppressions (`app/core/security.py:116`, `app/services/document/scanner.py:69`).
- **Pytest Functional, Security & Eval Suite (`92 passed, 1 skipped`):** Re-verified after Gate B (`4a2fe74`) in `engineering/evidence/phase_08/logs/gate_b_pytest.txt`.
- **Frontend (`apps/customer` & `apps/staff`):** `npm run typecheck`, `npm test` (`3+3`), and `npm run build` exited `0` (re-verified in Step 5).
- **`mypy --strict` for Three New Packages (`d89fecb`):** **0 errors** across `backend/app/services/privacy`, `backend/app/services/ai`, and `backend/app/services/tools/domains` (`Success: no issues found in 20 source files` under `--explicit-package-bases --follow-imports=silent`; see `engineering/evidence/phase_08/logs/mypy_strict_after.txt`).
- **Bandit `B324` Resolution (`4a2fe74`):** `VectorEmbedder` in `backend/app/services/rag/embedder.py` updated with `usedforsecurity=False` and documented in `docs/SECURITY.md` and `docs/decisions.md`. Re-running `bandit -r backend/app/services/rag` and `bandit -r backend/app -ll -ii` reported **0 issues** (`#nosec`: 0).

---

## Open Verification Items (`NOT VERIFIED` / `BLOCKED`)

### `BLOCKED` (2 items on this Windows host)
1. **`gitleaks` (`BLOCKED`):** `gitleaks` CLI is not installed on this Windows host (`engineering/evidence/phase_08/security/gitleaks.txt`). Verified only in CI once a CI run link is attached (`.github/workflows/ci-security-and-tests.yml`).
2. **`semgrep` (`BLOCKED`):** `semgrep` CLI is not installed / unsupported natively on Windows without WSL (`engineering/evidence/phase_08/security/semgrep.txt`). Verified only in CI once a CI run link is attached.

### `NOT VERIFIED` (3 items locally)
3. **Step 6 Completion Report Documentation (`NOT VERIFIED`):** Commit `61da217` (`AGENT_DESIGN_SUMMARY.md` and `PHASE_00..08_COMPLETION_REPORT.md`) is a documentation change and is not executable test/scan verification.
4. **Live PostgreSQL 16 RLS (`NOT VERIFIED`):** `backend/tests/test_rls_postgres_integration.py` skipped on SQLite (`POSTGRES_TEST_URL` unset). Requires PostgreSQL 16 non-superuser `app_user` run.
5. **Pre-existing `mypy` & Bandit Low Debt (`NOT VERIFIED` as fixed):**
   - `7` pre-existing out-of-scope `mypy --strict` errors in `app/core/security.py:115`, `app/core/database.py:20-21`, `app/models/conversation.py:38`, `app/models/user.py:20`, `app/models/tenant.py:28`, and `app/models/customer.py:19`, recorded in `docs/conversion/typing-debt.md`.
   - `3` pre-existing Low-severity Bandit string detections in `backend/app/api/v1/endpoints/auth.py:80`, `backend/app/core/config.py:104`, and `backend/scripts/check_env.py:7` (plus `384` `B101: assert_used` across `backend/tests/`), recorded in `engineering/evidence/phase_08/security/bandit_backend_no_tests.txt`.

---

## Open Bank & Compliance Decisions (`docs/decisions.md`)

- **`OR-1` (Open):** Branch/ATM/agent-network cash liquidity replenishment targets and SLAs before any solver or domain rules are implemented in `backend/app/services/optimisation/`.
- **`OR-2` (Open):** FX / treasury routing constraints (deferred until CBOS & sanctions decisions are finalized).
- **`LLM-1` (Compliance Open):** Choosing the real external LLM vendor/provider and finalizing its Data Processing Agreement (DPA), residency, and non-retention terms before enabling `ENABLE_EXTERNAL_LLM` (currently `False`, stub only).
