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

## 2026-11-29 SQLite Local Default Run (`banking/sqlite-local-2026-11-29` in `D:\banking-sqlite`)
- **Migrations (`DATABASE_URL=sqlite+aiosqlite:///./local.db`):**
  - `001_initial_multi_tenant_baseline.py` and `015_drop_support_desk_tables.py` gated PostgreSQL-only `vector` extension and `CASCADE` clauses on `dialect.name == "postgresql"`.
  - Added `020_add_missing_is_active_columns.py` after `PATCH /api/v1/tenants/settings` hit `sqlite3.OperationalError: no such column: audit_logs.is_active` (affecting 12 `BaseModel` tables whose migrations omitted `is_active`).
  - `python -m alembic upgrade head` and `python -m alembic current`: `020_add_missing_is_active_columns (head)`.
- **Dev Seed (`backend/scripts/seed_dev.py`):**
  - Refuses to run when `APP_ENV != development` (`EXIT=1`).
  - Seeds `tenant_enterprise_01`, demo banking data, and 6 `@conversabank.example.com` dev accounts (`customer`, `employee`, `risk`, `admin`, `hr`, `marketing`).
- **Live End-to-End Verification (Backend `127.0.0.1:8000`, Customer Vite `127.0.0.1:3000`, Staff Vite `127.0.0.1:3001`):**
  - `GET /api/v1/health`: HTTP 200, `"status":"healthy"`.
  - All 6 seeded logins (`@conversabank.example.com`): HTTP 200, `ok=True` with matching roles (`customer`, `employee`, `risk_officer`, `admin`, `hr`, `marketing`).
  - `PATCH /api/v1/tenants/settings` (`{"deployment_mode": "docker"}` as `admin`): HTTP 200, `"deployment_mode":"docker"`.
  - `GET /api/v1/audit?limit=3`: HTTP 200, `ORG_DEPLOYMENT_MODE_UPDATED` recorded with `prev_hash` (`0000...0000`) and `event_hash` (`8bead7f373da1b7a08cd70fff24fb26bfff3cc939e172f2ab3b4c04eaf80af98`).
  - `GET /api/v1/audit/verify`: HTTP 200, `{"valid":true,"checked_count":1,"broken_at_id":null}`.
  - `GET http://127.0.0.1:3000/` and `GET http://127.0.0.1:3001/`: HTTP 200.
  - Visual browser rendering via Chrome DevTools: **BLOCKED** (`Could not find DevToolsActivePort for chrome at C:\Users\Abo Sajid\AppData\Local\Google\Chrome\User Data\DevToolsActivePort (ENOENT)`).
- **Automated Verification (after all edits, with temporary `.env` and `local.db` removed):**
  - `python -m ruff check app --statistics`: exit 0 (0 errors).
  - `python -m pytest -q -rs`: `45 passed, 1 skipped in 2.65s` (`SKIPPED [1] tests\test_rls_postgres_integration.py:25: Skipped on SQLite / non-PostgreSQL: live PostgreSQL 16 + non-superuser role required (POSTGRES_TEST_URL unset or non-PostgreSQL)`). Note: tenant isolation is NOT enforced at the SQLite database layer.
  - `npm.cmd run typecheck`: passed (`@banking/customer-app` and `@banking/staff-app` `tsc --noEmit`).
  - `npm.cmd test`: passed (`@banking/customer-app` 3 passed, `@banking/staff-app` 3 passed).
  - `npm.cmd run build`: passed (`@banking/customer-app` built in 1.12s, `@banking/staff-app` built in 1.54s).

## 2026-11-29 Browser Verification Run (`banking/browser-check-2026-11-29` in `D:\banking-browser`, from `51a63f5`)
1. **Step 1 — Backend (`check_env.py`, `alembic upgrade head`, `uvicorn`):** **PASSED**
   - `python scripts/check_env.py`: `ENV CHECK PASSED`
   - `python -m alembic upgrade head` / `current`: `020_add_missing_is_active_columns (head)`
   - `python -m uvicorn app.main:app --host 127.0.0.1 --port 8000`: `Uvicorn running on http://127.0.0.1:8000`
2. **Step 2 — Health (`curl.exe -s http://127.0.0.1:8000/api/v1/health`):** **PASSED**
   - Response: `{"success":true,"data":{"status":"healthy","service":"BankingAIPlatform Backend Core","version":"0.1.0","environment":"development","components":{"database":{"status":"healthy","details":"PostgreSQL connected"},"redis":{"status":"healthy","details":"Broker configured"}}},"error":null,...}`
3. **Step 3 — Frontend (`npm ci && npm run dev`):** **PARTIAL / WORKAROUND**
   - `npm.cmd ci`: `added 188 packages, and audited 192 packages in 7s` (exit 0).
   - `npm.cmd run dev` at repo root: **FAILED** (`npm error Missing script: "dev"`).
   - Starting workspaces individually (`npm.cmd run dev --workspace=@banking/customer-app` and `--workspace=@banking/staff-app`): **PASSED**
     - Customer app: `http://localhost:3000/` (`VITE v6.4.6 ready in 1266 ms`)
     - Staff app: `http://localhost:3001/` (`VITE v6.4.6 ready in 605 ms`)
4. **Step 4 — Open Staff & Customer Apps in Browser:** **BLOCKED** (with `curl` fallback)
   - `chrome_devtools` MCP error:
     ```text
     Could not connect to Chrome. Check if Chrome is running and remote debugging is enabled by going to chrome://inspect/#remote-debugging.
     Cause: Could not find DevToolsActivePort for chrome at C:\Users\Abo Sajid\AppData\Local\Google\Chrome\User Data\DevToolsActivePort
     Cause: ENOENT: no such file or directory, open 'C:\Users\Abo Sajid\AppData\Local\Google\Chrome\User Data\DevToolsActivePort'
     ```
   - `curl.exe -i -s http://localhost:3000/`: `HTTP/1.1 200 OK`, `Content-Type: text/html`, `<title>ConversaBank Customer</title>`, `<div id="root"></div>`, `<script type="module" src="/src/main.tsx"></script>`.
   - `curl.exe -i -s http://localhost:3001/`: `HTTP/1.1 200 OK`, `Content-Type: text/html`, `<title>ConversaBank Staff Operations</title>`, `<div id="root"></div>`, `<script type="module" src="/src/main.tsx"></script>`.
5. **Step 5 — Seed Logins (`backend/scripts/seed_dev.py`):** **PARTIAL / WORKAROUND** (API verified; UI screens **BLOCKED** by Chrome DevTools)
   - `python scripts/seed_dev.py` from `backend/` without `PYTHONPATH`: **FAILED** (`ModuleNotFoundError: No module named 'app'`).
   - With `PYTHONPATH=.` and `APP_ENV=development`: **PASSED** (`Seeded 6 dev users and banking data for tenant 'tenant_enterprise_01'.`).
   - API login (`POST /api/v1/auth/login`) for all 6 `@conversabank.example.com` roles (`customer`, `employee`, `risk_officer`, `admin`, `hr`, `marketing`): HTTP 200, `ok=True`.
6. **Step 6 — Organization Setup (`deployment_mode`):** **PARTIAL** (API verified; UI selection **BLOCKED** by Chrome DevTools)
   - `PATCH /api/v1/tenants/settings` (`{"deployment_mode": "docker"}` as `admin`): HTTP 200, `"deployment_mode":"docker"`.
   - `GET /api/v1/audit?limit=3`: HTTP 200, `ORG_DEPLOYMENT_MODE_UPDATED`, `actor_id="admin_user_01"`, `prev_hash="0000...0000"`, `event_hash="57160bd357f1537e7ec147d5c3d442c11999bf4b9e8e872acb7232a8f2d6bb10"`.
7. **Step 7 — Audit Verify (`GET /api/v1/audit/verify`):** **PASSED**
   - HTTP 200: `{"success":true,"data":{"valid":true,"checked_count":1,"broken_at_id":null},...}`.
8. **Automated Checks (after removing temporary `.env` and `local.db`):**
   - `python -m ruff check app --statistics`: exit 0 (`0` errors).
   - `python -m pytest -q -rs`: `45 passed, 1 skipped in 2.16s` (`test_postgres_rls_cross_tenant_isolation` skipped on SQLite). Tenant isolation is NOT enforced at the database layer on SQLite.

## 2026-11-29 Screen Verification & Audit History Check (`banking/fix-ui-2026-11-29` in `D:\banking-fix-ui`)
1. **Health Dialect Fix (`0de3493`):**
   - Before (`tests/test_health_db_status.py`): `AssertionError: assert 'SQLite' in 'PostgreSQL connected'` (`1 failed, 1 passed`).
   - After (`health.py` derives label from `db.get_bind().dialect.name`): `2 passed in 0.21s`; live `GET /api/v1/health` returned `"details":"SQLite connected"`.
2. **Guide & Seed Script Fixes (`c63a32c`, `c746431`):**
   - `docs/RUN_LOCALLY.md`: replaced root `npm run dev` with `npm run dev --workspace=@banking/customer-app` (port 3000) and `npm run dev --workspace=@banking/staff-app` (port 3001).
   - `backend/scripts/seed_dev.py`: added `Path(__file__).resolve().parents[1]` to `sys.path`; running `python scripts/seed_dev.py` from `backend/` with no `PYTHONPATH` set succeeded (`Seeded 6 dev users and banking data for tenant 'tenant_enterprise_01'.`).
3. **Audit Verify Over Real History (5 admin actions):**
   - Performed 5 `PATCH /api/v1/tenants/settings` updates (`docker` -> `native` -> `cloud` -> `docker` -> `native`) as `admin@conversabank.example.com`: all HTTP 200 `ok=True`.
   - `GET /api/v1/audit/verify`: `{"success":true,"data":{"valid":true,"checked_count":5,"broken_at_id":null},"error":null,"meta":{"timestamp":"2026-11-29T21:24:48.504259+00:00","request_id":"898db810-5c88-44fc-857b-911d03d85480","tenant_id":"tenant_enterprise_01","version":"v1"},"pagination":null}`.
4. **Screen Verification (`docs/conversion/screens/` via Playwright headless Chromium):**
   - Chrome DevTools MCP remained `BLOCKED` (`DevToolsActivePort` `ENOENT`); headless Chromium via Python `playwright` succeeded for all 8 screens:
     - `docs/conversion/screens/customer-login.png`: "ConversaBank Customer Portal", top-right `العربية` toggle, `Email` / `Password` inputs, `Sign In` button.
     - `docs/conversion/screens/customer-home.png` (`customer`): "Accounts & Balances" (`****1042` checking `$2,500.00`, `****2088` savings `€1,800.00`), "Recent Transactions" (6 items), "New Transfer" form, "Card Controls" (`****4412 (active)` + `Block Card`), "How is this deployed?" (`Docker` / `Native` / `Cloud`), "Bilingual AI Assistant".
     - `docs/conversion/screens/staff-login.png`: "ConversaBank Staff Operations", `Staff session idle timeout: 10 minutes`, `العربية` toggle, `Email` / `Password` inputs, `Sign In` button.
     - `docs/conversion/screens/staff-employee.png` (`employee`): "Search Customers" (`Written Access Reason (Required)`, `Customer name`, `Search Customers`).
     - `docs/conversion/screens/staff-risk_officer.png` (`risk_officer`): "Search Customers", "How is this deployed?" (`Docker` / `Native` / `Cloud`), "Risk Alerts", "Approval Queue", "Audit Trail & Integrity" (`Verify Hash Chain` + audit log entries).
     - `docs/conversion/screens/staff-admin.png` (`admin`): same as `risk_officer` plus `Save Deployment Mode` button under "How is this deployed?".
     - `docs/conversion/screens/staff-hr.png` (`hr`): `Department Access: Policy & Operations Notices Only (No Account/Transaction Access)` and "Bank Policies" (`Retail Transfer & Card Security Policy (approved)`).
     - `docs/conversion/screens/staff-marketing.png` (`marketing`): `Department Access: Policy & Operations Notices Only (No Account/Transaction Access)` and "Bank Policies" (`Retail Transfer & Card Security Policy (approved)`).
5. **Automated Checks (after all edits, `.env` and `local.db` removed):**
   - `python -m ruff check app --statistics`: exit `0` (`0` errors).
   - `python -m pytest -q -rs`: `47 passed, 1 skipped in 2.14s` (`test_postgres_rls_cross_tenant_isolation` skipped on SQLite). Tenant isolation is NOT enforced at the SQLite database layer.
