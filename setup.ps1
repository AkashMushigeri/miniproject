# ConfiRoute Windows Setup Script
$ErrorActionPreference = "Stop"

Write-Host "[1/4] Installing frontend dependencies..." -ForegroundColor Cyan
npm install

if (-not (Test-Path ".venv")) {
    Write-Host "[2/4] Creating Python 3.11 virtual environment..." -ForegroundColor Cyan
    python -m venv .venv
}

Write-Host "[3/4] Installing backend & ML dependencies..." -ForegroundColor Cyan
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt

if (-not (Test-Path ".env")) {
    Write-Host "[4/4] Creating .env from .env.example with fresh JWT secret..." -ForegroundColor Cyan
    Copy-Item ".env.example" ".env"
    .\.venv\Scripts\python.exe -c "import secrets, pathlib; p = pathlib.Path('.env'); txt = p.read_text(); p.write_text(txt.replace('JWT_SECRET_KEY=', 'JWT_SECRET_KEY=' + secrets.token_urlsafe(32)))"
}

Write-Host "Initializing SQLite database and bootstrap accounts..." -ForegroundColor Cyan
.\.venv\Scripts\python.exe scripts\bootstrap_users.py

Write-Host "Setup complete! Next run .\download_data.ps1 then .\train.ps1" -ForegroundColor Green
