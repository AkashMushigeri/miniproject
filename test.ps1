# Run backend unit/integration tests, TypeScript check, and frontend build
$ErrorActionPreference = "Stop"

Write-Host "[1/3] Running Pytest suite..." -ForegroundColor Cyan
.\.venv\Scripts\python.exe -m pytest backend\tests -v

Write-Host "[2/3] Checking TypeScript types..." -ForegroundColor Cyan
npx tsc --noEmit

Write-Host "[3/3] Building Vite production bundle..." -ForegroundColor Cyan
npm run build

Write-Host "All checks passed!" -ForegroundColor Green
