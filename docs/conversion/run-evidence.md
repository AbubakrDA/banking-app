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
