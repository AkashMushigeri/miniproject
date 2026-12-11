"""Bootstrap initial database schema, fixed ADMIN/REVIEWER from env vars, and record model runs."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.config import get_settings
from backend.app.database import SessionLocal, init_db
from backend.app.models.audit import ModelRun
from backend.app.services.provisioning_service import provision_initial_accounts


def record_latest_model_run(db) -> None:
    settings = get_settings()
    metrics_path = Path(settings.REPORTS_DIR) / "metrics.json"
    if not metrics_path.exists():
        return
    metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
    exists = db.query(ModelRun).filter(ModelRun.model_version == "1.0.0").first()
    if exists is None:
        db.add(
            ModelRun(
                model_version="1.0.0",
                dataset_version="medmcqa-25k+medqa+pubmedqa+medlineplus",
                metrics_json=json.dumps(metrics.get("main_results", []), ensure_ascii=False),
                training_date=datetime.now(timezone.utc),
                artifact_path=settings.ARTIFACTS_DIR,
            )
        )
        print("[bootstrap] Recorded ModelRun 1.0.0 in database.")


def main() -> None:
    settings = get_settings()
    init_db()

    admin_email = (os.getenv("ADMIN_EMAIL") or settings.ADMIN_EMAIL or "").strip()
    admin_pw = (os.getenv("ADMIN_PASSWORD") or settings.ADMIN_PASSWORD or "").strip()
    rev_email = (os.getenv("REVIEWER_EMAIL") or settings.REVIEWER_EMAIL or "").strip()
    rev_pw = (os.getenv("REVIEWER_PASSWORD") or settings.REVIEWER_PASSWORD or "").strip()

    if not (admin_email and admin_pw and rev_email and rev_pw):
        raise SystemExit(
            "[bootstrap] ADMIN_EMAIL, ADMIN_PASSWORD, REVIEWER_EMAIL, and REVIEWER_PASSWORD "
            "must be set in .env or environment variables."
        )

    summary = provision_initial_accounts()
    print(f"[bootstrap] Fixed privileged accounts synced: {summary}")

    db = SessionLocal()
    try:
        record_latest_model_run(db)
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    main()
