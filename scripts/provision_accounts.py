"""
Idempotent fixed-account provisioning script for ConfiRoute.

Seeds the three fixed ConfiRoute accounts (USER, REVIEWER, ADMIN) using Argon2id hashing.
Additional REVIEWER or ADMIN accounts are prohibited by policy.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import secrets
import string
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.config import (
    FIXED_ADMIN_EMAIL,
    FIXED_REVIEWER_EMAIL,
    get_settings,
)
from backend.app.database import SessionLocal, init_db
from backend.app.models.audit import ModelRun
from backend.app.security.passwords import KNOWN_WEAK_PASSWORDS, validate_password_strength
from backend.app.services.provisioning_service import provision_initial_accounts


def generate_strong_password(length: int = 20) -> str:
    """Generate a cryptographically secure random password meeting all complexity rules."""
    upper = string.ascii_uppercase
    lower = string.ascii_lowercase
    digits = string.digits
    special = "!@#$%^&*-_=+"
    all_chars = upper + lower + digits + special
    required = [
        secrets.choice(upper),
        secrets.choice(lower),
        secrets.choice(digits),
        secrets.choice(special),
    ]
    rest = [secrets.choice(all_chars) for _ in range(max(8, length - len(required)))]
    chars = required + rest
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)


def _validate_prod_password(password: str, label: str) -> None:
    if password.strip().lower() in KNOWN_WEAK_PASSWORDS:
        raise ValueError(f"{label} password matches a prohibited development/weak password.")
    err = validate_password_strength(password, min_length=12, require_special=True)
    if err:
        raise ValueError(f"{label} password rejected: {err}")


def _record_model_run(db) -> None:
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
        print("[provision] Recorded ModelRun 1.0.0 in database.")


def main() -> int:
    parser = argparse.ArgumentParser(description="ConfiRoute fixed account provisioning tool.")
    parser.add_argument("--admin-email", default="")
    parser.add_argument("--reviewer-email", default="")
    args, _ = parser.parse_known_args()

    if args.admin_email and args.admin_email.strip().lower() != FIXED_ADMIN_EMAIL:
        print(
            f"[provision] ERROR: Additional ADMIN accounts are disabled. Fixed ADMIN email is {FIXED_ADMIN_EMAIL}.",
            file=sys.stderr,
        )
        return 1
    if args.reviewer_email and args.reviewer_email.strip().lower() != FIXED_REVIEWER_EMAIL:
        print(
            f"[provision] ERROR: Additional REVIEWER accounts are disabled. Fixed REVIEWER email is {FIXED_REVIEWER_EMAIL}.",
            file=sys.stderr,
        )
        return 1

    init_db()
    summary = provision_initial_accounts()
    for role, email in summary.items():
        print(f"[provision] Verified fixed {role.upper()} account: {email}")

    db = SessionLocal()
    try:
        _record_model_run(db)
        db.commit()
    finally:
        db.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
