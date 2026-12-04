# Build indexes, train Tier 1 & Tier 2 models, calibrate, and evaluate
$ErrorActionPreference = "Stop"

Write-Host "[1/6] Building TF-IDF and SparseBM25 knowledge base indexes..." -ForegroundColor Cyan
.\.venv\Scripts\python.exe -m ml.build_index

Write-Host "[2/6] Training Tier 1 Logistic Regression ranker..." -ForegroundColor Cyan
.\.venv\Scripts\python.exe -m ml.train_tier1 --max-train 4000 --max-val 1000

Write-Host "[3/6] Training PubMedQA context classifier..." -ForegroundColor Cyan
.\.venv\Scripts\python.exe -m ml.pubmedqa_model

Write-Host "[4/6] Training Tier 2 BM25 + Gradient Boosting verifier..." -ForegroundColor Cyan
.\.venv\Scripts\python.exe -m ml.train_tier2 --max-train 2000 --max-val 600

Write-Host "[5/6] Calibrating confidence models on medmcqa_cal..." -ForegroundColor Cyan
.\.venv\Scripts\python.exe -m ml.calibrate

Write-Host "[6/6] Running held-out evaluation and generating reports..." -ForegroundColor Cyan
.\.venv\Scripts\python.exe -m ml.evaluate --max-medmcqa 800 --max-medqa 400

.\.venv\Scripts\python.exe scripts\bootstrap_users.py
Write-Host "Training and evaluation complete!" -ForegroundColor Green
