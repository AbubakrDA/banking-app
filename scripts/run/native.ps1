$ErrorActionPreference = "Stop"

$RootDir = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $RootDir

if (Test-Path ".env") {
    Get-Content ".env" | ForEach-Object {
        if ($_ -match "^\s*([^#][^=]+)=(.*)$") {
            [System.Environment]::SetEnvironmentVariable($matches[1].Trim(), $matches[2].Trim(), "Process")
        }
    }
}

$PgHost = if ($env:POSTGRES_SERVER) { $env:POSTGRES_SERVER } else { "localhost" }
$PgPort = if ($env:POSTGRES_PORT) { $env:POSTGRES_PORT } else { "5432" }
$RedisHost = if ($env:REDIS_HOST) { $env:REDIS_HOST } else { "localhost" }
$RedisPort = if ($env:REDIS_PORT) { $env:REDIS_PORT } else { "6379" }
$BackendHost = if ($env:BACKEND_HOST) { $env:BACKEND_HOST } else { "127.0.0.1" }
$BackendPort = if ($env:BACKEND_PORT) { $env:BACKEND_PORT } else { "8000" }

if (-not (Get-Command pg_isready -ErrorAction SilentlyContinue)) {
    Write-Error "PostgreSQL 16 client tools (pg_isready) not found in PATH."
    exit 1
}
& pg_isready -h $PgHost -p $PgPort | Out-Null

if (-not (Get-Command redis-cli -ErrorAction SilentlyContinue)) {
    Write-Error "redis-cli not found in PATH."
    exit 1
}
& redis-cli -h $RedisHost -p $RedisPort ping | Out-Null

Set-Location (Join-Path $RootDir "backend")
& python -m scripts.check_env
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& alembic upgrade head
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$BackendProc = Start-Process -FilePath "python" -ArgumentList "-m", "uvicorn", "app.main:app", "--host", $BackendHost, "--port", $BackendPort -PassThru
try {
    Set-Location $RootDir
    Start-Process -FilePath "npm.cmd" -ArgumentList "run", "dev", "--workspace=@banking/customer-app"
    & npm.cmd run dev --workspace=@banking/staff-app
} finally {
    if ($BackendProc -and -not $BackendProc.HasExited) {
        Stop-Process -Id $BackendProc.Id -Force
    }
}
