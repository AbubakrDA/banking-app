# Agent Design Migration — Verification Evidence

Repository: `AbubakrDA/banking-app`
Branch: `banking/agent-design-2026-12-01` (from `banking/browser-check-2026-11-29` @ `d48d41b`)

---

## Phase 0: Baseline Verification

### Ruff (`backend`)
Command:
```powershell
cd backend && python -m ruff check app --statistics
```
Output:
```text
(0 errors, exit 0)
```
Approved `BLE001` boundary suppressions verified in `backend/app/`:
- `app\core\security.py:116`: `except Exception:  # noqa: BLE001 - fail-closed JWT boundary must return None on any malformed token`
- `app\services\document\scanner.py:69`: `except Exception as exc:  # noqa: BLE001 - fail-closed malware scanner quarantines on any unexpected scanner or protocol error`

Status: **PASSED**

### Pytest (`backend`)
Command:
```powershell
cd backend && python -m pytest -q -rs
```
Output:
```text
...........................................s..                           [100%]
=========================== short test summary info ===========================
SKIPPED [1] tests\test_rls_postgres_integration.py:25: Skipped on SQLite / non-PostgreSQL: live PostgreSQL 16 + non-superuser role required (POSTGRES_TEST_URL unset or non-PostgreSQL)
45 passed, 1 skipped in 2.96s
```
Note: Live PostgreSQL RLS test (`test_rls_postgres_integration.py`) remains `UNVERIFIED` on this SQLite host.

Status: **PASSED**

### Frontend (`npm run typecheck && npm test && npm run build`)
Command:
```cmd
npm ci && npm run typecheck && npm test && npm run build
```
Output:
```text
> @banking/customer-app@0.1.0 typecheck: tsc --noEmit (exit 0)
> @banking/staff-app@0.1.0 typecheck: tsc --noEmit (exit 0)

> @banking/customer-app@0.1.0 test: 3 passed (3)
> @banking/staff-app@0.1.0 test: 3 passed (3)

> @banking/customer-app@0.1.0 build: built in 1.33s
> @banking/staff-app@0.1.0 build: built in 1.14s
frontend exit=0
```
Status: **PASSED**
