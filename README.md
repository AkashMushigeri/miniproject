# ConfiRoute — Confidence-Aware Medical Question Answering Using Intelligent AI Routing and Human-in-the-Loop Verification

> **Educational Prototype Disclaimer:** ConfiRoute is an academic engineering mini project and educational medical QA prototype. It is **not** a clinically validated healthcare product and does not provide professional medical diagnosis, treatment, or emergency medical services.

## Overview

ConfiRoute accepts educational medical questions (free-text questions, four-option MCQs, and PubMed abstract context queries), retrieves supporting medical evidence locally, predicts candidate answers using trained Scikit-learn ML models, measures three confidence signals, and intelligently routes every question through three tiers:

- **Tier 1 (GREEN, score $\ge 0.80$):** Lightweight TF-IDF retrieval + Logistic Regression ranker (or IDF-weighted extractive answer) released directly when supported by evidence and free of risk flags.
- **Tier 2 (YELLOW, $0.50 \le \text{score} < 0.80$):** Independent verification using Sparse Okapi BM25 retrieval + `HistGradientBoostingClassifier` + contradiction checks.
- **Tier 3 (RED, score $< 0.50$, abstention, vague input, or high-risk rule match):** Held in a persistent human-in-the-loop review queue (`REVIEWER` / `ADMIN` roles) with an audit trail.

## Technology Stack

- **Frontend:** React 19, TypeScript, Vite, Tailwind CSS, Recharts, Lucide React (`src/`, including integrated landing page at `/`) + standalone copy (`landing page/`)
- **Backend:** Python 3.11, FastAPI, Uvicorn, Pydantic v2, SQLAlchemy, SQLite (`backend/`)
- **Machine Learning:** Scikit-learn, Pandas, NumPy, SciPy, Sparse Okapi BM25 (`ml/bm25.py`), Joblib, Matplotlib (`ml/`)
- **Security:** Argon2id (`argon2-cffi`), JWT (`PyJWT`) with server-side logout revocation, role-based authorization (`USER`, `REVIEWER`, `ADMIN`)
- **Testing:** Pytest, FastAPI `TestClient`, Playwright Chromium E2E, TypeScript compiler (`tsc`), Vite production build

## Project Structure

```text
miniproject/
├── src/                    # React + TypeScript frontend
│   ├── components/         # Sidebar, VerdictCard, Gauge, SignalBars, Charts, TriageBar
│   ├── pages/              # LandingPage, AuthPage, ChatPage, ReviewQueuePage, SideBySidePage, DashboardPage
│   ├── styles/landing.css  # Scoped styles for integrated landing page
│   ├── lib/api.ts          # Authenticated REST API client & safe CSV helper
│   ├── types.ts            # Shared TypeScript interfaces
│   └── App.tsx             # History API routing (/ -> /app), auth gating, periodic refresh
├── landing page/           # Static HTML/CSS/JS project landing page
├── backend/
│   ├── app/
│   │   ├── main.py         # FastAPI entry point + CORS + lifespan
│   │   ├── config.py       # Pydantic BaseSettings (.env)
│   │   ├── database.py     # SQLAlchemy engine, WAL SQLite, versioned init_db()
│   │   ├── models/         # users, revoked_tokens, cases, model_predictions, reviews, audit_logs, settings, model_runs
│   │   ├── schemas/        # Pydantic request/response schemas
│   │   ├── routes/         # auth, cases, review, dashboard, system
│   │   ├── security/       # Argon2 hashing, JWT auth, RBAC, sliding-window rate limiter
│   │   └── services/       # Singleton model loader, Case serializer, audit logging
│   ├── tests/              # Pytest unit & API integration suite
│   └── requirements.txt
├── ml/
│   ├── download_data.py    # Real dataset downloader (MedMCQA, MedQA, PubMedQA, MedlinePlus)
│   ├── preprocess.py       # Leak-free cleaning, deduplication, stratified splits (seed=42)
│   ├── bm25.py             # Vectorized Sparse Okapi BM25 retriever
│   ├── build_index.py      # Builds local TF-IDF & SparseBM25 KB from permitted training/MedlinePlus docs
│   ├── features.py         # Shared Tier 1 & Tier 2 question-option-evidence features
│   ├── train_tier1.py      # Trains Tier 1 Logistic Regression option ranker
│   ├── train_tier2.py      # Trains Tier 2 HistGradientBoosting verifier
│   ├── pubmedqa_model.py   # Separate context-based classifier for PubMedQA (yes/no/maybe)
│   ├── calibrate.py        # Isotonic probability calibration on medmcqa_cal
│   ├── safety.py           # Conservative medical safety rules & prompt-injection sanitizer
│   ├── routing.py          # Three-tier confidence & safety routing engine
│   ├── gemini_adapter.py   # Optional Gemini API grounding adapter (disabled by default)
│   ├── inference.py        # Production inference bundle
│   └── evaluate.py         # Held-out evaluation + CSV/JSON/PNG report generation
├── scripts/
│   ├── bootstrap_users.py  # Initializes SQLite & provisions local ADMIN / REVIEWER / USER accounts
│   └── e2e_browser_test.py # Automated Playwright browser E2E test
├── docs/                   # Architecture, ER/DFD/Flowchart diagrams, API ref, ML report, Viva guide
├── reports/                # metrics.json, dataset_statistics.json, tables/main_results.csv, PNG plots
├── data/                   # raw/, processed/, DATA_SOURCES.md
├── artifacts/              # Trained Joblib models & retrieval indexes
├── setup.ps1               # Windows setup script
├── download_data.ps1       # Dataset download & preprocessing script
├── train.ps1               # Index, train, calibrate, and evaluate script
├── start.ps1               # Starts FastAPI (8000) & Vite (5173)
├── test.ps1                # Runs Pytest, tsc, and Vite build
└── .env.example
```

## Quick Start (Windows PowerShell)

1. **First-time setup** (installs npm packages, creates `.venv`, installs Python deps, creates `.env`, initializes SQLite):
   ```powershell
   .\setup.ps1
   ```
2. **Download & preprocess real datasets**:
   ```powershell
   .\download_data.ps1
   ```
3. **Build indexes, train Tier 1 & Tier 2, calibrate, and evaluate**:
   ```powershell
   .\train.ps1
   ```
4. **Start the application** (Backend at `http://localhost:8000`, Swagger at `http://localhost:8000/docs`, Frontend at `http://localhost:5173`):
   ```powershell
   .\start.ps1
   ```
5. **Run all tests**:
   ```powershell
   .\test.ps1
   .\.venv\Scripts\python.exe scripts\e2e_browser_test.py
   ```

### Manual Commands (Cross-Platform Reference)

```powershell
npm install
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.\.venv\Scripts\python.exe -m ml.download_data
.\.venv\Scripts\python.exe -m ml.preprocess --subset-size 25000
.\.venv\Scripts\python.exe -m ml.build_index
.\.venv\Scripts\python.exe -m ml.train_tier1 --max-train 4000 --max-val 1000
.\.venv\Scripts\python.exe -m ml.pubmedqa_model
.\.venv\Scripts\python.exe -m ml.train_tier2 --max-train 2000 --max-val 600
.\.venv\Scripts\python.exe -m ml.calibrate
.\.venv\Scripts\python.exe -m ml.evaluate --max-medmcqa 800 --max-medqa 400
.\.venv\Scripts\python.exe scripts\bootstrap_users.py
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
npm run dev
```

## Provisioned Privileged Accounts

Public registration on the UI always creates a `USER` account. The fixed `REVIEWER` and `ADMIN` accounts are provisioned securely and idempotently on startup from environment variables (`ADMIN_EMAIL`, `ADMIN_PASSWORD`, `REVIEWER_EMAIL`, `REVIEWER_PASSWORD` in `.env` or Render Environment Variables):

| Role | Portal Route | Capabilities |
| --- | --- | --- |
| `USER` | `/login`, `/register` | Ask questions, personal history, conversations, side-by-side compare, personal dashboard/export |
| `REVIEWER` | `/reviewer/login` | Access reviewer dashboard and review queue; approve, correct, or reject held cases with audit notes |
| `ADMIN` | `/admin/login` | System analytics, user & query management, reviewer monitoring, settings, audit logs |

## Documentation

- [System Architecture, Flowchart, DFD & ER Diagram](docs/ARCHITECTURE.md)
- [ML Methodology, Dataset Citations, Evaluation & Model Card](docs/ML_METHODOLOGY_AND_EVALUATION.md)
- [REST API Reference & RBAC Matrix](docs/API_REFERENCE.md)
- [Demonstration Guide & Viva Q&A](docs/DEMO_AND_VIVA_GUIDE.md)
- [Dataset Provenance](data/DATA_SOURCES.md)
