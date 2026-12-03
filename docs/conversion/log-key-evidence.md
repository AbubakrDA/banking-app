# Startup Log Encryption Key Enforcement — Verification Evidence

Branch: `security/log-key-required-2026-12-03` (branched from `security/log-access-2026-12-03` @ `3aa83db`)

## Summary of Changes
- `backend/app/core/log_crypto.py`:
  - Added `_resolve_app_env()` checking `APP_ENV` (falling back to `ENVIRONMENT`, defaulting to `development`).
  - Enforced `RuntimeError` in `get_log_encryption_key()` whenever `LOG_ENCRYPTION_KEY` is unset and `app_env != "development"` (no ephemeral in-memory key fallback outside `development`).
  - Added `validate_log_encryption_startup()` to fail fast on startup outside `development` when `LOG_ENCRYPTION_KEY` is unset, and log a `WARNING` in `development` when falling back to an ephemeral in-memory key.
- `backend/app/main.py`:
  - Called `validate_log_encryption_startup()` inside `lifespan(app)` right after `setup_logging()`.
- `backend/scripts/check_env.py`:
  - Added `LOG_ENCRYPTION_KEY` presence check in `validate_env()` appending `LOG_ENCRYPTION_KEY must be set when APP_ENV=<app_env>.` whenever `app_env != "development"` and `LOG_ENCRYPTION_KEY` is empty.
- `backend/tests/conftest.py`:
  - Provided a per-process ephemeral `Fernet.generate_key()` only when `ENVIRONMENT == "test"` and `LOG_ENCRYPTION_KEY` is unset (never committed to the repo).
- `backend/tests/test_log_security_hardening.py`:
  - Added `test_startup_refuses_production_without_log_key_and_warns_in_development` covering `production` failure (`lifespan` and `check_env.validate_env()`), `staging` failure (`get_log_encryption_key()`), `development` startup with `WARNING` log via `setup_logging()`, and `production` success when `LOG_ENCRYPTION_KEY` is configured.

## Tool Verification Outputs

### 1. Ruff (`backend/`)
Command:
```powershell
python -m ruff check app scripts/check_env.py tests/conftest.py tests/test_log_security_hardening.py
```
Output:
```text
All checks passed!
RUFF_EXIT=0
```

### 2. Mypy Strict (`backend/`)
Command (`log_crypto.py` and `check_env.py`):
```powershell
python -m mypy --strict --explicit-package-bases --follow-imports=silent app/core/log_crypto.py scripts/check_env.py
```
Output:
```text
Success: no issues found in 2 source files
MYPY_CORE_EXIT=0
```

Command (`app/main.py`):
```powershell
python -m mypy --strict --explicit-package-bases --follow-imports=silent app/main.py
```
Output:
```text
app\main.py:44: error: Function is missing a return type annotation  [no-untyped-def]
app\main.py:44: error: Function is missing a type annotation for one or more parameters  [no-untyped-def]
Found 2 errors in 1 file (checked 1 source file)
MYPY_MAIN_EXIT=1
```
*(Note: `app/main.py:44` is pre-existing `security_headers_middleware(request: Request, call_next)` untyped middleware signature; the `validate_log_encryption_startup()` call added in `app/main.py` introduced no mypy errors.)*

### 3. Pytest (`backend/`)
Targeted test run (`tests/test_log_security_hardening.py`):
```powershell
python -m pytest tests/test_log_security_hardening.py -v
```
Output:
```text
tests/test_log_security_hardening.py::test_logs_admin_only_and_risk_officer_limited_to_transfer_tracking PASSED [ 16%]
tests/test_log_security_hardening.py::test_logs_stepup_session_expires_after_configurable_idle_timeout PASSED [ 33%]
tests/test_log_security_hardening.py::test_no_direct_file_access_to_logs_or_storage_data PASSED [ 50%]
tests/test_log_security_hardening.py::test_log_fields_encrypted_at_rest_and_unreadable_without_env_key PASSED [ 66%]
tests/test_log_security_hardening.py::test_log_retention_default_90_days_and_audited_purge PASSED [ 83%]
tests/test_log_security_hardening.py::test_startup_refuses_production_without_log_key_and_warns_in_development PASSED [100%]

============================== 6 passed in 0.60s ==============================
```

Full suite run (after final edit):
```powershell
python -m pytest -q -rs
```
Output:
```text
........................................................................ [ 70%]
.........................s....                                           [100%]
=========================== short test summary info ===========================
SKIPPED [1] tests\test_rls_postgres_integration.py:25: Skipped on SQLite / non-PostgreSQL: live PostgreSQL 16 + non-superuser role required (POSTGRES_TEST_URL unset or non-PostgreSQL)
101 passed, 1 skipped in 3.64s
```
