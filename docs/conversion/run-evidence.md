# Local Run Verification Evidence

## 1. `backend/scripts/check_env.py` — `VERIFIED`
- **Failure check (`APP_ENV=production`, default `SECRET_KEY`, empty `DATABASE_URL`, `ALLOW_DEV_STATIC_JWT_SECRET=true`):**
  ```text
  ENV CHECK FAILED: DATABASE_URL is missing.
  ENV CHECK FAILED: SECRET_KEY must be overridden with a 32+ char non-default secret when APP_ENV=production.
  ENV CHECK FAILED: ALLOW_DEV_STATIC_JWT_SECRET must be false when APP_ENV=production.
  EXIT=1
  ```
- **Success check (`APP_ENV=development`, `DATABASE_URL=sqlite+aiosqlite:///./test.db`):**
  ```text
  ENV CHECK PASSED
  EXIT=0
  ```

## 2. Native Run (`scripts/run/native.ps1`, `scripts/run/native.sh`) — `UNTESTED` (Blocked by missing local PostgreSQL 16 & Redis)
- Pre-flight check executed:
  ```text
  D:\banking-run\scripts\run\native.ps1 : PostgreSQL 16 client tools (pg_isready) not found in PATH.
  ```
- Full `alembic upgrade head` + `uvicorn` + `npm run dev` startup is `UNTESTED` on this host.

## 3. Docker Run (`scripts/run/docker.ps1`, `scripts/run/docker.sh`) — `UNTESTED` (Blocked by missing `docker` CLI)
- `.env` bootstrap executed and failed on `docker`:
  ```text
  Created .env from .env.example
  & : The term 'docker' is not recognized as the name of a cmdlet, function, script file, or operable program.
  ```
- Full `docker compose up --build` startup is `UNTESTED` on this host.

## 2026-11-29 E2E Run (`banking/e2e-2026-11-29` in `D:\banking-e2e`)

### Option A: Docker
1. `powershell -ExecutionPolicy Bypass -File .\scripts\run\docker.ps1` — **FAILED (`BLOCKED`)**
   ```text
   Created .env from .env.example
   & : The term 'docker' is not recognized as the name of a cmdlet, function, script file, or operable program.
   ```
2. `docker compose ps` — **UNTESTED** (blocked by missing `docker` CLI)
3. `docker compose exec backend alembic upgrade head` — **UNTESTED** (blocked by missing `docker` CLI)
4. `curl -s http://localhost:8000/api/v1/health` — **UNTESTED** (blocked by missing `docker` CLI)
5. Browser check (staff and customer apps) — **UNTESTED** (blocked by missing `docker` CLI)
6. `docker compose down` — **UNTESTED**

### Option B: Native
1. `psql --version`, `redis-server --version` — **FAILED (`BLOCKED`)** (neither `psql` nor `redis-server` is installed on this host)
2. `powershell -ExecutionPolicy Bypass -File .\scripts\run\native.ps1` — **FAILED (`BLOCKED`)**
   ```text
   D:\banking-e2e\scripts\run\native.ps1 : PostgreSQL 16 client tools (pg_isready) not found in PATH.
   ```
3. `alembic upgrade head` in `backend/` — **UNTESTED** (blocked by missing PostgreSQL 16)
4. Health & browser check — **UNTESTED**

## 2026-11-29 Docker E2E Run (`banking/update-2026-11-29b` in `D:\banking-update3`)
1. `powershell -ExecutionPolicy Bypass -File .\scripts\run\docker.ps1` — **BLOCKED**
   ```text
   Created .env from .env.example
   & : The term 'docker' is not recognized as the name of a cmdlet, function, script file, or operable program.
   ```
2. `docker compose ps` — **UNTESTED** (`BLOCKED`: Docker not installed on host)
3. `docker compose exec backend alembic upgrade head` — **UNTESTED** (`BLOCKED`: Docker not installed on host)
4. `curl -s http://localhost:8000/api/v1/health` — **UNTESTED** (`BLOCKED`: Docker not installed on host)
5. Browser check (staff and customer apps) — **UNTESTED** (`BLOCKED`: Docker not installed on host)
6. Organization setup deployment-mode E2E check — **UNTESTED** (`BLOCKED`: Docker not installed on host)
7. `docker compose down` — **UNTESTED** (`BLOCKED`: Docker not installed on host)

## 2026-11-29 Local Run Verification (`docs/RUN_LOCALLY.md` on `banking/run-local-verified-2026-11-29`)
- **Step 1 — Option Chosen:** **Option B (Native)**, because `docker` is not installed on this Windows host.
- **Step 2 — Configure (`.env` redacted & `python scripts/check_env.py`):**
  - Initial run following `docs/RUN_LOCALLY.md` verbatim (`copy .env.example .env`, redacted secrets set, `cd backend && python scripts/check_env.py`): **FAILED** (`ENV CHECK FAILED: DATABASE_URL is missing.`, `EXIT=1`) because `check_env.py` did not load `../.env`.
  - Fixed `backend/scripts/check_env.py` (commit `0624ae3`) to load `backend/.env` or repo-root `../.env` when present, then re-ran `cd backend && python scripts/check_env.py`: **PASSED** (`ENV CHECK PASSED`, `EXIT=0`).
  - Also updated `docs/RUN_LOCALLY.md` (commit `48e48bb`) expected Alembic head revision from `018_org_deployment_mode` to `019_audit_chain_seq`.
- **Step 3 — Start the app (Option B native):** **BLOCKED**
  - Command: `powershell -ExecutionPolicy Bypass -File .\scripts\run\native.ps1`
  - Exact output:
    ```text
    D:\banking-local\scripts\run\native.ps1 : PostgreSQL 16 client tools (pg_isready) not found in PATH.
    ```
  - Neither PostgreSQL 16 (with pgvector) nor Redis 7 is installed on this host.
- **Step 4 — Live Health, Browser, Login, Org Setup, Audit Verify:** **BLOCKED** (depends on Step 3).
- **Step 6 — Automated Verification:**
  - `python -m ruff check app --statistics`: `0` errors (`All checks passed!`).
  - `python -m pytest -q -rs`: `45 passed, 1 skipped in 2.67s` (`SKIPPED [1] tests\test_rls_postgres_integration.py:25: Live PostgreSQL 16 + non-superuser role unavailable (POSTGRES_TEST_URL unset)`).
