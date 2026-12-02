$ErrorActionPreference = "Stop"

if ([string]::IsNullOrWhiteSpace($env:POSTGRES_APP_USER_PASSWORD)) {
    Write-Error "POSTGRES_APP_USER_PASSWORD environment variable must be set."
    exit 1
}

$PgDataDir = if ($env:PG_DATA_DIR) { $env:PG_DATA_DIR } else { Join-Path $env:LOCALAPPDATA "banking-ai-pg16" }
$PgPort = if ($env:PG_PORT) { $env:PG_PORT } else { "5433" }
$PgLog = Join-Path $PgDataDir "postgres.log"

if (-not (Test-Path (Join-Path $PgDataDir "PG_VERSION"))) {
    New-Item -ItemType Directory -Path $PgDataDir -Force | Out-Null
    & initdb -D $PgDataDir -U postgres --auth-local=trust --auth-host=scram-sha-256
}

$statusOut = & pg_ctl -D $PgDataDir status 2>&1
if ($LASTEXITCODE -ne 0) {
    & pg_ctl -D $PgDataDir -l $PgLog -o "-p $PgPort" start
}

$sql = @"
DO `$`$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_user') THEN
    EXECUTE format('CREATE ROLE app_user LOGIN PASSWORD %L NOSUPERUSER NOBYPASSRLS', :'app_pw');
  END IF;
END
`$`$;
SELECT 'CREATE DATABASE banking_test OWNER postgres'
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = 'banking_test')\gexec
GRANT CONNECT ON DATABASE banking_test TO app_user;
"@

$sql | & psql -h localhost -p $PgPort -U postgres -v ON_ERROR_STOP=1 -v "app_pw=$env:POSTGRES_APP_USER_PASSWORD"

Write-Host "PostgreSQL 16 running on localhost:$PgPort."
Write-Host "Set POSTGRES_TEST_URL in PowerShell:"
Write-Host "  `$env:POSTGRES_TEST_URL = `"postgresql+asyncpg://app_user:`$env:POSTGRES_APP_USER_PASSWORD@localhost:$PgPort/banking_test`""
