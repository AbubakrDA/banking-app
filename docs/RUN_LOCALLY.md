# Run the app locally

Status: **not yet run end to end.** The steps below come from the repository's scripts and compose file. Record your result in `docs/conversion/run-evidence.md` when you run them.

## 1. Set your own secrets (both options)

Copy the example and edit it before the first run. The example contains placeholders, not working secrets.

    cp .env.example .env            # Windows: copy .env.example .env

Change at least:
- `SECRET_KEY` to a random string of 32 or more characters.
- `POSTGRES_PASSWORD` and the password inside `DATABASE_URL` to the same value.
- `S3_ACCESS_KEY` and `S3_SECRET_KEY` to values of your choice (used by MinIO).

Keep `ALLOW_DEV_STATIC_JWT_SECRET=true` and `APP_ENV=development` for local runs only. Do not use them in any shared or production environment.

The run scripts copy `.env.example` to `.env` only when `.env` is missing, so they will not replace your edits.

## Option A: Docker

Requirements: Docker Desktop (or Docker Engine with the Compose plugin), running.

Windows (PowerShell):

    powershell -ExecutionPolicy Bypass -File .\scripts\run\docker.ps1

Linux or macOS:

    bash scripts/run/docker.sh

Then, in a second terminal:

    docker compose ps                                   # all services should be healthy
    docker compose exec backend alembic upgrade head    # should end at 018_org_deployment_mode
    curl -s http://localhost:8000/api/v1/health

Open the frontend at http://localhost:3000 (the compose file maps port 3000).

Stop with `docker compose down`. Add `-v` only if you want to delete the database volume.

## Option B: Native (no Docker)

Requirements:
- PostgreSQL 16 with the pgvector extension, running on localhost:5432.
- Redis 7, running on localhost:6379.
- Python 3.12 and Node.js (LTS).

Start the backend and frontend with the native script:

    powershell -ExecutionPolicy Bypass -File .\scripts\run\native.ps1     # Windows
    bash scripts/run/native.sh                                             # Linux or macOS

The script checks for `pg_isready` and the other tools before it starts. If a tool is missing, it stops and says which one.

If you prefer to run the steps yourself:

    cd backend
    python -m pip install -r requirements.txt
    alembic upgrade head
    python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

    # second terminal, from the repository root
    npm ci
    npm run dev

Check the backend: http://127.0.0.1:8000/api/v1/health

Frontend ports depend on the dev server (Vite usually prints the URL). Check the terminal output.

## Environment check

Before starting the backend, you can check the configuration:

    cd backend
    python scripts/check_env.py

It fails with a clear message if the database URL is missing, the secret is still the default, or dev-only settings are on outside development.

## Known limits

- The live PostgreSQL RLS test (`tests/test_rls_postgres_integration.py`) is skipped unless `POSTGRES_TEST_URL` is set. Until it runs and passes, tenant isolation at the database layer is unverified.
- Banking integrations (mobile money, agent network, cross-border transfers) are stubs and off by default. They do not connect to any real bank or provider.
- Cloud deployment is a stub. Selecting it in organization setup records the choice but does not deploy anything.
- The Arabic and English screens and the organization setup were built and tested with unit tests, not yet checked by eye in a browser.

## If something fails

Record the exact command and the full error output in `docs/conversion/run-evidence.md`, mark the step FAILED, and stop. Do not change a security setting to get past an error.
