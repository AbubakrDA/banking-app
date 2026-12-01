# Step 3 Security Scan Summary (`backend/`)

Saved under `engineering/evidence/phase_08/security/`. No findings were suppressed (`# nosec` = 0).

## 1. Bandit (`bandit 1.9.4`) — `VERIFIED` (Findings Reported)

| Scan Scope | Command | Metrics | Output File |
|---|---|---|---|
| Whole `backend/` | `python -m bandit -r backend -x backend/.venv -f txt` | `13,383` LOC; High: `2`, Medium: `0`, Low: `387` (`#nosec`: 0) | `bandit_whole_backend.txt` |
| `backend/` excluding `backend/tests/` | `python -m bandit -r backend -x backend/tests -f txt` | `11,071` LOC; High: `2`, Medium: `0`, Low: `3` (`#nosec`: 0) | `bandit_backend_no_tests.txt` |
| `backend/app` (CI flags `-ll -ii`) | `python -m bandit -r backend/app -ll -ii -f txt` | `9,761` LOC; High/High: `2` | `bandit_app_ci_ll_ii.txt` |
| `backend/app` (all severities) | `python -m bandit -r backend/app -f txt` | `9,761` LOC; High: `2`, Low: `2` | `bandit_app.txt` |

### Findings List (Un-suppressed)
1. **High / High (`B324: hashlib`):** `backend/app/services/rag/embedder.py:27` and `:36` — `hashlib.md5(...)` called without `usedforsecurity=False` (pre-existing RAG embedding hash).
2. **Low / Medium (`B106: hardcoded_password_funcarg`):** `backend/app/api/v1/endpoints/auth.py:80` — `token_type="Bearer"`.
3. **Low / Medium (`B105: hardcoded_password_string`):** `backend/app/core/config.py:104` — production validator comparison string `"banking-ai-platform-dev-secret-key-change-in-production-min32chars"`.
4. **Low / Medium (`B105: hardcoded_password_string`):** `backend/scripts/check_env.py:7` — `DEFAULT_DEV_SECRET` comparison constant.
5. **Low / High (`B101: assert_used`):** 384 standard `assert` statements across `backend/tests/`.

Zero Bandit findings in any file introduced or modified in Phases 1–7 (`privacy/redaction.py`, `ai/budget.py`, `ai/coordinator.py`, `ai/subagents/*`, `ai/llm_gateway.py`, `ai/prompt_guard.py`, `tools/domains/*`, `infrastructure/agent_tracing.py`).

## 2. Gitleaks — `BLOCKED`
- `gitleaks` CLI is not installed on this Windows host (`CommandNotFoundException`). Recorded in `gitleaks.txt`. Runs in GitHub Actions (`gitleaks/gitleaks-action@v2`).

## 3. Semgrep — `BLOCKED`
- `semgrep` CLI is not installed on this Windows host (`CommandNotFoundException`), WSL is not installed, and `pip install semgrep` stalled on `opentelemetry` dependency backtracking (native `semgrep-core` also requires POSIX/WSL). Recorded in `semgrep.txt`. Runs in GitHub Actions (`semgrep/semgrep-action@v1`).
