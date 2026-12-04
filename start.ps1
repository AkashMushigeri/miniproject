# Start ConfiRoute FastAPI backend (port 8000) and Vite frontend (port 5173)
$ErrorActionPreference = "Stop"

Write-Host "Bootstrapping database..." -ForegroundColor Cyan
.\.venv\Scripts\python.exe scripts\bootstrap_users.py

Write-Host "Starting FastAPI backend on http://localhost:8000 (Swagger: http://localhost:8000/docs)..." -ForegroundColor Cyan
$backend = Start-Process -FilePath ".\.venv\Scripts\python.exe" -ArgumentList "-m", "uvicorn", "backend.app.main:app", "--host", "127.0.0.1", "--port", "8000" -PassThru

Write-Host "Starting Vite frontend on http://localhost:5173..." -ForegroundColor Cyan
try {
    npm run dev
} finally {
    if ($backend -and -not $backend.HasExited) {
        Stop-Process -Id $backend.Id -Force
    }
}
