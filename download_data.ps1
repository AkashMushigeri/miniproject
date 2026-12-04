# Download and preprocess real medical datasets (MedMCQA, MedQA, PubMedQA, MedlinePlus)
$ErrorActionPreference = "Stop"

Write-Host "[1/2] Downloading datasets..." -ForegroundColor Cyan
.\.venv\Scripts\python.exe -m ml.download_data

Write-Host "[2/2] Preprocessing and creating leak-free splits..." -ForegroundColor Cyan
.\.venv\Scripts\python.exe -m ml.preprocess --subset-size 25000

Write-Host "Dataset preparation complete." -ForegroundColor Green
