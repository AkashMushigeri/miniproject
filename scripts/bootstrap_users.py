"""Bootstrap initial database schema, local development accounts, and record model runs."""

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
from backend.app.models.user import User
from backend.app.security.passwords import KNOWN_WEAK_PASSWORDS, hash_password


def upsert_user(db, name: str, email: str, password: str, role: str) -> None:
    email_norm = email.strip().lower()
    existing = db.query(User).filter(User.email == email_norm).first()
    if existing is None:
        db.add(
            User(
                name=name,
                email=email_norm,
                password_hash=hash_password(password),
                role=role,
                is_active=True,
                must_change_password=False,
                created_at=datetime.now(timezone.utc),
            )
        )
        print(f"[bootstrap] Created {role} user: {email_norm}")
    else:
        print(f"[bootstrap] Existing user kept: {email_norm} (role={existing.role})")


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
    is_prod = settings.APP_ENV.strip().lower() == "production"

    admin_email = os.getenv("BOOTSTRAP_ADMIN_EMAIL", "admin@confiroute.org")
    admin_pw = os.getenv("BOOTSTRAP_ADMIN_PASSWORD", "")
    rev_email = os.getenv("BOOTSTRAP_REVIEWER_EMAIL", "reviewer@confiroute.org")
    rev_pw = os.getenv("BOOTSTRAP_REVIEWER_PASSWORD", "")
    stu_email = os.getenv("BOOTSTRAP_USER_EMAIL", "student@confiroute.org")
    stu_pw = os.getenv("BOOTSTRAP_USER_PASSWORD", "")

    if is_prod:
        for label, pw in (("BOOTSTRAP_ADMIN_PASSWORD", admin_pw), ("BOOTSTRAP_REVIEWER_PASSWORD", rev_pw)):
            if not pw or pw.strip().lower() in KNOWN_WEAK_PASSWORDS:
                raise SystemExit(
                    f"[bootstrap] Refusing to run in production without strong {label}. "
                    "Use `python scripts/provision_accounts.py` instead."
                )
    else:
        admin_pw = admin_pw or "AdminPass123!"
        rev_pw = rev_pw or "ReviewerPass123!"
        stu_pw = stu_pw or "StudentPass123!"

    init_db()
    db = SessionLocal()
    try:
        upsert_user(db, "ConfiRoute Admin", admin_email, admin_pw, "ADMIN")
        upsert_user(db, "Dr. Clinical Reviewer", rev_email, rev_pw, "REVIEWER")
        if not is_prod and stu_pw:
            upsert_user(db, "Medical Student", stu_email, stu_pw, "USER")
        record_latest_model_run(db)
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    main()
