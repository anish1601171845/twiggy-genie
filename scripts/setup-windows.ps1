# Native Windows setup (PowerShell 7+). Requires Python 3.12, Node 22 and a PostgreSQL 16 server.
# Usage:  pwsh -File scripts/setup-windows.ps1
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    $secret = python scripts/generate_secret.py
    (Get-Content ".env") -replace "JWT_SECRET=replace-with-generated-secret", "JWT_SECRET=$secret" |
        ForEach-Object { $_ -replace "@postgres:5432", "@localhost:5432" } | Set-Content ".env"
    Write-Host "Created .env with a generated JWT secret."
}

Set-Location backend
python -m venv .venv
. .\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
Copy-Item ..\.env .env -Force
alembic upgrade head
python -m scripts.seed_database
Write-Host "Backend ready. Start it with:  cd backend; .\.venv\Scripts\Activate.ps1; uvicorn app.main:app --port 8000"

Set-Location ..\frontend
npm ci
Copy-Item .env.example .env.local -Force
Write-Host "Frontend ready. Start it with:  cd frontend; npm run dev"
