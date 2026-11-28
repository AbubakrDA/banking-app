#!/usr/bin/env bash
set -euo pipefail

if [ -z "${POSTGRES_APP_USER_PASSWORD:-}" ]; then
  echo "ERROR: POSTGRES_APP_USER_PASSWORD environment variable must be set." >&2
  exit 1
fi

PG_DATA_DIR="${PG_DATA_DIR:-$HOME/.local/share/banking-ai-pg16}"
PG_PORT="${PG_PORT:-5433}"
PG_LOG="${PG_DATA_DIR}/postgres.log"

if [ ! -d "$PG_DATA_DIR" ] || [ ! -f "$PG_DATA_DIR/PG_VERSION" ]; then
  mkdir -p "$PG_DATA_DIR"
  initdb -D "$PG_DATA_DIR" -U postgres --auth-local=trust --auth-host=scram-sha-256
fi

if ! pg_ctl -D "$PG_DATA_DIR" status >/dev/null 2>&1; then
  pg_ctl -D "$PG_DATA_DIR" -l "$PG_LOG" -o "-p $PG_PORT -k $PG_DATA_DIR" start
fi

psql -h localhost -p "$PG_PORT" -U postgres -v ON_ERROR_STOP=1 -v app_pw="$POSTGRES_APP_USER_PASSWORD" <<'SQL'
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_user') THEN
    EXECUTE format('CREATE ROLE app_user LOGIN PASSWORD %L NOSUPERUSER NOBYPASSRLS', :'app_pw');
  END IF;
END
$$;
SELECT 'CREATE DATABASE banking_test OWNER postgres'
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = 'banking_test')\gexec
GRANT CONNECT ON DATABASE banking_test TO app_user;
SQL

echo "PostgreSQL 16 running on localhost:${PG_PORT}."
echo "Export POSTGRES_TEST_URL using your POSTGRES_APP_USER_PASSWORD:"
echo "  export POSTGRES_TEST_URL=\"postgresql+asyncpg://app_user:\${POSTGRES_APP_USER_PASSWORD}@localhost:${PG_PORT}/banking_test\""
