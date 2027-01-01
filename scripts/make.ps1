# Windows-friendly Makefile runner when GNU make is not on PATH.
# Usage: .\scripts\make.ps1 lint

param(
    [Parameter(Position = 0)]
    [string]$Target = "help",
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$Rest
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $Root

function Invoke-ComposeTest {
    param([Parameter(ValueFromRemainingArguments = $true)][string[]]$Args)
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        & docker compose run --rm -T test @Args
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    } finally {
        $ErrorActionPreference = $prev
    }
}

# Prefer `python -m uv` so targets work when the uv binary is not on PATH.
$Uv = "python -m uv"

function Invoke-Backend($cmd) {
    Push-Location backend
    try {
        Invoke-Expression $cmd
    } finally {
        Pop-Location
    }
}

function Test-WebToolchainReady {
    return (Test-Path web/package.json) -and (Test-Path web/node_modules/next)
}

function Invoke-Web($cmd) {
    if (-not (Test-WebToolchainReady)) { return }
    Push-Location web
    try {
        Invoke-Expression $cmd
    } finally {
        Pop-Location
    }
}

switch ($Target) {
    "up" {
        if (-not (Test-Path .env)) { throw "Run ./scripts/setup.sh first (or create .env from .env.example)" }
        docker compose up -d --build
        Write-Host ""
        Write-Host "Web UI:  http://localhost:3000"
        Write-Host "API docs: http://localhost:8000/docs"
    }
    "down" { docker compose down }
    "logs" { docker compose logs -f }
    "migrate" {
        if (-not (Test-Path .env)) { throw "Run ./scripts/setup.sh first" }
        docker compose run --rm migrate
    }
    "revision" { Write-Host "TODO: alembic revision --autogenerate" }
    "seed" {
        if (-not (Test-Path .env)) { throw "Run ./scripts/setup.sh first" }
        Invoke-Backend "$Uv run python scripts/seed_admin.py"
    }
    "test" {
        if (-not (Test-Path .env)) { throw "Run ./scripts/setup.sh first" }
        Invoke-ComposeTest uv run pytest -q
        Invoke-Web "npm run test --if-present"
    }
    "lint" {
        if (-not (Test-Path .env)) { throw "Run ./scripts/setup.sh first" }
        Invoke-ComposeTest uv run ruff check src tests
        Invoke-ComposeTest uv run ruff format --check src tests
        Invoke-Web "npm run lint --if-present"
    }
    "typecheck" {
        if (-not (Test-Path .env)) { throw "Run ./scripts/setup.sh first" }
        Invoke-ComposeTest uv run mypy
        Invoke-Web "npm run typecheck --if-present"
    }
    "eval" {
        Invoke-ComposeTest uv run pytest -q -m eval
    }
    "eval-live" {
        if (-not (Test-Path .env)) { throw "Run ./scripts/setup.sh first" }
        docker compose run --rm -T -e EVAL_LIVE=1 api python -m multiagent_os.evals.retrieval
    }
    "e2e" { Write-Host "TODO: end-to-end tests (Playwright or equivalent)" }
    "backup" { Write-Host "TODO: pg_dump backup for self-hosted Postgres" }
    "restore" { Write-Host "TODO: restore from pg_dump" }
    default {
        Write-Host "Targets: up down logs migrate revision seed test lint typecheck eval eval-live e2e backup restore"
        exit 1
    }
}