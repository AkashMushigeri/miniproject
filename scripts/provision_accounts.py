"""
Secure production account provisioning script for ConfiRoute.

Creates or updates initial ADMIN and optional REVIEWER accounts using Argon2id hashing.
Rejects weak or development passwords and never stores plaintext credentials.

Usage examples:
  # Using environment variables:
  PROVISION_ADMIN_EMAIL=admin@hospital.org PROVISION_ADMIN_PASSWORD=... python scripts/provision_accounts.py

  # Generating cryptographically strong initial passwords (prints once to stdout):
  PROVISION_ADMIN_EMAIL=admin@hospital.org python scripts/provision_accounts.py --generate-passwords --print-generated-once

  # Interactive secure prompt (hidden input):
  python scripts/provision_accounts.py --interactive
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from getpass import getpass
import json
import os
from pathlib import Path
import secrets
import string
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.config import get_settings
from backend.app.database import SessionLocal, init_db
from backend.app.models.audit import ModelRun
from backend.app.models.user import User
from backend.app.security.passwords import (
    KNOWN_WEAK_PASSWORDS,
    hash_password,
    validate_password_strength,
)
from backend.app.services.audit_service import log_audit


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


def _provision_user(
    db,
    *,
    name: str,
    email: str,
    password: str,
    role: str,
    must_change_password: bool = False,
) -> None:
    email_norm = email.strip().lower()
    if "@" not in email_norm:
        raise ValueError(f"Invalid email address: {email}")
    _validate_prod_password(password, role)

    now = datetime.now(timezone.utc)
    existing = db.query(User).filter(User.email == email_norm).first()
    if existing is None:
        user = User(
            name=name.strip(),
            email=email_norm,
            password_hash=hash_password(password),
            role=role,
            is_active=True,
            must_change_password=must_change_password,
            created_at=now,
            updated_at=now,
        )
        db.add(user)
        db.flush()
        log_audit(
            db,
            user.id,
            "provision.create_user",
            entity_id=user.id,
            metadata={"role": role, "email": email_norm},
        )
        print(f"[provision] Created {role} account: {email_norm}")
    else:
        print(f"[provision] Existing {existing.role} account kept unchanged: {email_norm}")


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
    parser = argparse.ArgumentParser(description="ConfiRoute production account provisioning tool.")
    parser.add_argument("--admin-email", default=os.getenv("ADMIN_EMAIL") or os.getenv("PROVISION_ADMIN_EMAIL") or os.getenv("BOOTSTRAP_ADMIN_EMAIL") or "")
    parser.add_argument("--admin-name", default=os.getenv("ADMIN_NAME") or os.getenv("PROVISION_ADMIN_NAME", "ConfiRoute Administrator"))
    parser.add_argument("--reviewer-email", default=os.getenv("REVIEWER_EMAIL") or os.getenv("PROVISION_REVIEWER_EMAIL") or os.getenv("BOOTSTRAP_REVIEWER_EMAIL") or "")
    parser.add_argument("--reviewer-name", default=os.getenv("REVIEWER_NAME") or os.getenv("PROVISION_REVIEWER_NAME", "Clinical Reviewer"))
    parser.add_argument("--interactive", action="store_true", help="Prompt interactively for emails/passwords.")
    parser.add_argument("--generate-passwords", action="store_true", help="Generate strong random initial passwords when env vars are omitted.")
    parser.add_argument("--print-generated-once", action="store_true", help="Display generated random passwords once in TTY output.")
    args = parser.parse_args()

    admin_email = args.admin_email.strip()
    admin_pw = (os.getenv("ADMIN_PASSWORD") or os.getenv("PROVISION_ADMIN_PASSWORD") or os.getenv("BOOTSTRAP_ADMIN_PASSWORD") or "").strip()
    rev_email = args.reviewer_email.strip()
    rev_pw = (os.getenv("REVIEWER_PASSWORD") or os.getenv("PROVISION_REVIEWER_PASSWORD") or os.getenv("BOOTSTRAP_REVIEWER_PASSWORD") or "").strip()

    if args.interactive:
        if not admin_email:
            admin_email = input("Administrator email: ").strip()
        if not admin_pw:
            admin_pw = getpass("Administrator password (min 12 chars, mixed case + digit + symbol): ")
        if not rev_email:
            rev_email = input("Initial Reviewer email (optional, press Enter to skip): ").strip()
        if rev_email and not rev_pw:
            rev_pw = getpass("Reviewer password (min 12 chars, mixed case + digit + symbol): ")

    if not admin_email:
        print("[provision] ERROR: Administrator email is required (PROVISION_ADMIN_EMAIL or --admin-email).", file=sys.stderr)
        return 1

    generated_creds: list[tuple[str, str, str]] = []
    if not admin_pw:
        if args.generate_passwords:
            admin_pw = generate_strong_password()
            generated_creds.append(("ADMIN", admin_email, admin_pw))
        else:
            print(
                "[provision] ERROR: Administrator password missing. Set PROVISION_ADMIN_PASSWORD, pass --interactive, or use --generate-passwords.",
                file=sys.stderr,
            )
            return 1

    if rev_email and not rev_pw:
        if args.generate_passwords:
            rev_pw = generate_strong_password()
            generated_creds.append(("REVIEWER", rev_email, rev_pw))
        else:
            print(
                "[provision] ERROR: Reviewer email provided without password. Set PROVISION_REVIEWER_PASSWORD or use --generate-passwords.",
                file=sys.stderr,
            )
            return 1

    init_db()
    db = SessionLocal()
    try:
        _provision_user(
            db,
            name=args.admin_name,
            email=admin_email,
            password=admin_pw,
            role="ADMIN",
            must_change_password=bool(args.generate_passwords),
        )
        if rev_email and rev_pw:
            _provision_user(
                db,
                name=args.reviewer_name,
                email=rev_email,
                password=rev_pw,
                role="REVIEWER",
                must_change_password=True,
            )
        _record_model_run(db)
        db.commit()
    except ValueError as exc:
        db.rollback()
        print(f"[provision] VALIDATION ERROR: {exc}", file=sys.stderr)
        return 1
    finally:
        db.close()

    if generated_creds and args.print_generated_once:
        print("\n[provision] Generated initial credentials (store securely and rotate on first sign-in):")
        for role, email, pw in generated_creds:
            print(f"  {role} | {email} | {pw}")
    elif generated_creds:
        print("[provision] Strong random passwords were generated. Re-run with --print-generated-once if you need them displayed once, or reset via Admin Portal.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
