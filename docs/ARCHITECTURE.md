# ConfiRoute System Architecture

## 1. High-Level Architecture

ConfiRoute uses a clean, local-first three-tier architecture designed for an academic engineering mini project running on a standard student laptop:

1. **Frontend (`src/`)**: React 19, TypeScript, Vite, Tailwind CSS, Recharts, and Lucide Icons. Communicates asynchronously with FastAPI via `src/lib/api.ts` using Bearer JWT tokens.
2. **Backend API (`backend/app/`)**: Python 3.11 + FastAPI + Uvicorn + SQLAlchemy + SQLite (`confiroute.db`). Handles Argon2 password hashing, JWT authentication, role-based authorization (`USER`, `REVIEWER`, `ADMIN`), case persistence, review workflows, analytics, and CSV export.
3. **Machine Learning & Safety Engine (`ml/`)**: Scikit-learn TF-IDF + Logistic Regression (Tier 1), Sparse Okapi BM25 + HistGradientBoostingClassifier (Tier 2), Isotonic probability calibration, PubMedQA context classifier, conservative medical safety layer, and three-tier confidence router.

## 2. System Flowchart

```mermaid
flowchart TD
    A["Authenticated User submits Medical Question (+ optional A/B/C/D options or PubMed context)"] --> B["Medical Safety & Vagueness Layer (ml/safety.py)"]
    B --> C["Tier 1: TF-IDF Retrieval + Logistic Regression (or Extractive Grounded QA)"]
    C --> D["Compute 3 Measurable Signals: S1 (Model Prob), S2 (Consistency), S3 (Evidence Support)"]
    D --> E["Composite Score: C = 0.4*S1 + 0.3*S2 + 0.3*S3"]
    E --> F{"High-Risk, Emergency, Vague, or Abstained?"}
    F -- "Yes" --> R["RED Route: Hold for Human Review (Pending)"]
    F -- "No" --> G{"C >= 0.80 & Evidence OK?"}
    G -- "Yes (GREEN)" --> G1["Direct Answer Released with Citations & Disclaimer"]
    G -- "No: 0.50 <= C < 0.80 (YELLOW)" --> T2["Tier 2: Sparse BM25 Retrieval + HistGradientBoosting Verifier"]
    G -- "No: C < 0.50" --> R
    T2 --> H{"Tier 2 Score >= 0.80 & No Contradiction?"}
    H -- "Yes (YELLOW)" --> T2A["Verified Answer Released with Evidence & Disclaimer"]
    H -- "No" --> R
    R --> Q["Human Review Queue (REVIEWER / ADMIN): Approve, Edit, or Reject"]
    Q --> DB["SQLite Persistence (cases, model_predictions, reviews, audit_logs)"]
```

## 3. Data Flow Diagram (DFD)

```mermaid
flowchart LR
    U["User / Reviewer / Admin (Browser)"] -->|HTTPS/JSON + JWT| API["FastAPI REST API"]
    API -->|Argon2 / JWT / RBAC| AUTH["Security Layer"]
    API -->|ORM Queries| DB[("SQLite Database")]
    API -->|Inference Request| ML["ConfiRoute ML Bundle"]
    ML -->|Read Index| KB[("Local Artifacts: TF-IDF, SparseBM25, LogReg, GBDT, Calibrators")]
    ML -->|Optional Grounding| GEM["Gemini API (Disabled by Default)"]
    DATA["Datasets: MedMCQA, MedQA, PubMedQA, MedlinePlus"] -->|download_data.py + preprocess.py| PROC[("Processed JSONL Splits")]
    PROC -->|build_index.py + train_*.py + calibrate.py| KB
```

## 4. Database Entity-Relationship (ER) Diagram

```mermaid
erDiagram
    users ||--o{ cases : asks
    users ||--o{ reviews : performs
    users ||--o{ audit_logs : triggers
    cases ||--o{ model_predictions : produces
    cases ||--o| reviews : receives

    users {
        int id PK
        string name
        string email UK
        string password_hash
        string role
        datetime created_at
        bool is_active
    }

    cases {
        int id PK
        int user_id FK
        text question
        text options_json
        string subject
        string route
        string confidence_band
        bool risk_flag
        string risk_reason
        string status
        text final_answer
        text routing_reason
        datetime created_at
        datetime updated_at
    }

    model_predictions {
        int id PK
        int case_id FK
        string model_name
        string model_version
        int tier
        text predicted_answer
        float confidence
        text signals_json
        text evidence_json
        float latency_ms
        datetime created_at
    }

    reviews {
        int id PK
        int case_id FK,UK
        int reviewer_id FK
        string decision
        text edited_answer
        text note
        datetime reviewed_at
    }

    audit_logs {
        int id PK
        int user_id FK
        string action
        string entity_id
        datetime timestamp
        text metadata_json
    }

    settings {
        int id PK
        string setting_key UK
        text setting_value
        datetime updated_at
    }

    model_runs {
        int id PK
        string model_version
        string dataset_version
        text metrics_json
        datetime training_date
        string artifact_path
    }
```
