# Run the app locally

Status: **Verified locally with SQLite (Option B)** for backend API, migrations, dev seed, seeded logins, organization setup, audit chain verification, and Vite dev server HTTP responses. Visual browser rendering was `BLOCKED` by missing Chrome remote debugging (`DevToolsActivePort`). Docker (Option A) and PostgreSQL 16 (Option C) are also supported. Record results in `docs/conversion/run-evidence.md`.

## 1. Set your own secrets (all options)

Copy the example and edit it before the first run. The example contains placeholders, not working secrets.

    cp .env.example .env            # Windows: copy .env.example .env

Change at least:
- `SECRET_KEY` to a random string of 32 or more characters.
- If using Docker (Option A) or PostgreSQL (Option C), set `POSTGRES_PASSWORD` and the password inside `DATABASE_URL` to the same value, and set `S3_ACCESS_KEY` / `S3_SECRET_KEY`.

Keep `ALLOW_DEV_STATIC_JWT_SECRET=true` and `APP_ENV=development` for local runs only. Do not use them in any shared or production environment.

The run scripts copy `.env.example` to `.env` only when `.env` is missing, so they will not replace your edits.

## Option B: Native with SQLite (default local path)

Requirements:
- Python 3.12 and Node.js (LTS).
- No Docker, PostgreSQL, or Redis installation required (`DATABASE_URL=sqlite+aiosqlite:///./local.db` is the default in `.env.example`).

> **Security note (SQLite):** On SQLite, **tenant isolation is not enforced at the database layer** (PostgreSQL Row-Level Security migration `013` is a no-op on SQLite). Application-level tenant, role, ownership, approval, and audit checks still apply. The live RLS test (`tests/test_rls_postgres_integration.py`) stays skipped on SQLite. Use PostgreSQL 16 (Option A or Option C) whenever database-layer RLS is required.

Start with the native script (automatically skips `pg_isready` and `redis-cli` checks when `DATABASE_URL` starts with `sqlite`):

    powershell -ExecutionPolicy Bypass -File .\scripts\run\native.ps1     # Windows
    bash scripts/run/native.sh                                             # Linux or macOS

Or run the steps yourself:

    cd backend
    python -m pip install -r requirements.txt
    python scripts/check_env.py
    python -m alembic upgrade head              # ends at 020_add_missing_is_active_columns
    python scripts/seed_dev.py                  # optional: dev-only sample tenant & accounts
    python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

    # second terminal, from the repository root
    npm ci
    npm run dev --workspace=@banking/customer-app   # port 3000

    # third terminal, from the repository root
    npm run dev --workspace=@banking/staff-app      # port 3001

Check the backend: http://127.0.0.1:8000/api/v1/health
Customer app: http://localhost:3000/
Staff app: http://localhost:3001/

### Dev-only seed accounts (`backend/scripts/seed_dev.py`)

`backend/scripts/seed_dev.py` refuses to run unless `APP_ENV=development`. It seeds `tenant_enterprise_01`, demo banking data, and six development-only accounts (default password from `DEV_SEED_PASSWORD` or `DevBankPass123!`):
- `customer@conversabank.example.com` (`customer`)
- `employee@conversabank.example.com` (`employee`)
- `risk@conversabank.example.com` (`risk_officer`)
- `admin@conversabank.example.com` (`admin`)
- `hr@conversabank.example.com` (`hr`)
- `marketing@conversabank.example.com` (`marketing`)

Do not use these accounts or `seed_dev.py` outside local development.

## Option C: Native with PostgreSQL 16 (optional)

Requirements:
- PostgreSQL 16 with the pgvector extension, running on localhost:5432.
- Redis 7, running on localhost:6379.
- Python 3.12 and Node.js (LTS).

In `.env`, replace the default SQLite `DATABASE_URL` with the commented PostgreSQL URL (for example `postgresql+asyncpg://banking_user:<password>@localhost:5432/banking_db`), then run `scripts/run/native.ps1` or `scripts/run/native.sh`. Because `DATABASE_URL` no longer starts with `sqlite`, the native scripts will enforce `pg_isready` and `redis-cli` checks before starting.

## Option A: Docker

Requirements: Docker Desktop (or Docker Engine with the Compose plugin), running.

Windows (PowerShell):

    powershell -ExecutionPolicy Bypass -File .\scripts\run\docker.ps1

Linux or macOS:

    bash scripts/run/docker.sh

Then, in a second terminal:

    docker compose ps                                   # all services should be healthy
    docker compose exec backend alembic upgrade head    # should end at 020_add_missing_is_active_columns
    curl -s http://localhost:8000/api/v1/health

Open the frontend at http://localhost:3000 (the compose file maps port 3000).

Stop with `docker compose down`. Add `-v` only if you want to delete the database volume.

## Environment check

Before starting the backend, you can check the configuration:

    cd backend
    python scripts/check_env.py

It fails with a clear message if the database URL is missing, the secret is still the default, or dev-only settings are on outside development.

## Known limits

- On SQLite, database-layer Row-Level Security is not active; the live PostgreSQL RLS test (`tests/test_rls_postgres_integration.py`) is skipped unless `POSTGRES_TEST_URL` is set to a PostgreSQL URL.
- Banking integrations (mobile money, agent network, cross-border transfers) are stubs and off by default. They do not connect to any real bank or provider.
- Cloud deployment is a stub. Selecting it in organization setup records the choice but does not deploy anything.
- Browser visual inspection via Chrome DevTools was blocked on this Windows host (`DevToolsActivePort` missing).

## If something fails

Record the exact command and the full error output in `docs/conversion/run-evidence.md`, mark the step FAILED, and stop. Do not change a security setting to get past an error.
