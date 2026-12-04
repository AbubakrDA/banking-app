#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT_DIR"

if [ -f ".env" ]; then
  set -a
  # shellcheck disable=SC1091
  source .env
  set +a
fi

DB_URL="${DATABASE_URL:-sqlite+aiosqlite:///./local.db}"
export DATABASE_URL="$DB_URL"
PG_HOST="${POSTGRES_SERVER:-localhost}"
PG_PORT="${POSTGRES_PORT:-5432}"
REDIS_HOST="${REDIS_HOST:-localhost}"
REDIS_PORT="${REDIS_PORT:-6379}"
BACKEND_HOST="${BACKEND_HOST:-127.0.0.1}"
BACKEND_PORT="${BACKEND_PORT:-8000}"

if [[ "$DB_URL" == sqlite* ]]; then
  echo "Skipping PostgreSQL check (DATABASE_URL uses SQLite: $DB_URL)"
  echo "Skipping Redis check (optional in SQLite local development mode)"
else
  if ! command -v pg_isready >/dev/null 2>&1; then
    echo "ERROR: PostgreSQL 16 client tools (pg_isready) not found in PATH." >&2
    exit 1
  fi
  pg_isready -h "$PG_HOST" -p "$PG_PORT" >/dev/null

  if ! command -v redis-cli >/dev/null 2>&1; then
    echo "ERROR: redis-cli not found in PATH." >&2
    exit 1
  fi
  redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" ping >/dev/null
fi

cd "$ROOT_DIR/backend"
python -m scripts.check_env
alembic upgrade head

uvicorn app.main:app --host "$BACKEND_HOST" --port "$BACKEND_PORT" &
BACKEND_PID=$!
trap 'kill "$BACKEND_PID" 2>/dev/null || true' EXIT

cd "$ROOT_DIR"
npm run dev --workspace=@banking/customer-app &
npm run dev --workspace=@banking/staff-app
