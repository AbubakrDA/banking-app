# ConversaBank — Intelligent Banking AI Layer

An AI-powered Intelligent Banking Layer that sits on top of a bank's existing core systems without replacing them:

```
Customer / Employee → Banking AI Layer → Bank APIs → Core Banking Systems
```

## Repository Structure

- `backend/` — FastAPI + SQLAlchemy async API, RBAC, surface isolation (`customer`, `staff`, `both`), maker-checker approvals, tamper-evident hash-chained audit log, bilingual AI layer (Arabic, English, mixed), and bank-selectable integration registry.
- `apps/customer/` — Customer web and Capacitor-ready mobile app (biometric/PIN background lock, privacy shield, idempotent transfers, card controls, bilingual AI chat).
- `apps/staff/` — Separate staff operations build with its own login, 10-minute idle timeout, written-reason customer search, risk/approvals/audit consoles, and department-restricted (`hr`, `marketing`) views.
- `packages/shared/` — Shared TypeScript types, in-memory token `apiClient`, and EN/AR translations (contains no screens).
- `scripts/local/` — Native non-Docker PostgreSQL 16 helper scripts (`postgres.sh`, `postgres.ps1`).
- `docs/` — Security posture (`docs/SECURITY.md`), architectural decisions (`docs/decisions.md`), department requirements (`docs/requirements.md`), integrations (`docs/integrations.md`), and compliance (`docs/compliance/cbos.md`).

## Running Locally

### Option A (Docker)

```bash
docker compose up -d
```

### Option B (native) — Running without Docker

#### 1. Install PostgreSQL 16 (optional for live RLS tests; SQLite is used when `POSTGRES_TEST_URL` is unset)
- **Windows:** `winget install -e --id PostgreSQL.PostgreSQL.16` or official EDB installer
- **Ubuntu/Debian:** `sudo apt-get install postgresql-16`
- **macOS (Homebrew):** `brew install postgresql@16`

#### 2. Start local PostgreSQL 16 on port `5433` with `app_user` (`NOSUPERUSER`, `NOBYPASSRLS`)
Set `POSTGRES_APP_USER_PASSWORD` in your environment (never hard-coded):

**PowerShell:**
```powershell
$env:POSTGRES_APP_USER_PASSWORD = "<choose-a-password>"
.\scripts\local\postgres.ps1
$env:POSTGRES_TEST_URL = "postgresql+asyncpg://app_user:$env:POSTGRES_APP_USER_PASSWORD@localhost:5433/banking_test"
```

**Bash:**
```bash
export POSTGRES_APP_USER_PASSWORD="<choose-a-password>"
bash scripts/local/postgres.sh
export POSTGRES_TEST_URL="postgresql+asyncpg://app_user:${POSTGRES_APP_USER_PASSWORD}@localhost:5433/banking_test"
```

#### 3. Backend Lint & Tests
```bash
cd backend
python -m pip install -r requirements.txt
python -m ruff check app
python -m pytest -q -rs
```

#### 4. Frontend (`apps/customer` & `apps/staff`)
```bash
npm ci
npm run typecheck
npm test
npm run build
```
