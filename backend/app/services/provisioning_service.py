"""Repeatable, idempotent initial ADMIN and REVIEWER provisioning from environment variables."""

from __future__ import annotations

from datetime import datetime, timezone
import logging
import os

from sqlalchemy.orm import Session

from backend.app import database
from backend.app.config import get_settings
from backend.app.models.user import User
from backend.app.security.passwords import (
    KNOWN_WEAK_PASSWORDS,
    hash_password,
    validate_password_strength,
)
from backend.app.services.audit_service import log_audit

logger = logging.getLogger(__name__)


def ensure_provisioned_account(
    db: Session,
    *,
    name: str,
    email: str,
    password: str,
    role: str,
    is_production: bool = False,
) -> User | None:
    """
    Idempotently create an initial account if it does not already exist.
    Never creates duplicate accounts and never overwrites an existing user's credentials.
    """
    email_norm = (email or "").strip().lower()
    pw = (password or "").strip()
    if not email_norm or not pw:
        return None
    if "@" not in email_norm:
        raise ValueError(f"Invalid {role} email address configured: {email}")

    if is_production and pw.lower() in KNOWN_WEAK_PASSWORDS:
        raise ValueError(f"{role} password matches a prohibited weak/development password.")

    err = validate_password_strength(pw, min_length=10 if is_production else 8)
    if err:
        raise ValueError(f"{role} password rejected: {err}")

    existing = db.query(User).filter(User.email == email_norm).first()
    if existing is not None:
        return existing

    now = datetime.now(timezone.utc)
    user = User(
        name=(name or role.title()).strip(),
        email=email_norm,
        password_hash=hash_password(pw),
        role=role.upper(),
        is_active=True,
        must_change_password=False,
        created_at=now,
        updated_at=now,
    )
    db.add(user)
    db.flush()
    log_audit(
        db,
        user.id,
        "provision.startup_create_user",
        entity_id=user.id,
        metadata={"role": user.role, "email": email_norm},
    )
    logger.info("Provisioned initial %s account: %s", user.role, email_norm)
    return user


def provision_initial_accounts() -> dict[str, str]:
    """
    Provision initial ADMIN and REVIEWER accounts from backend environment variables:
      ADMIN_EMAIL / ADMIN_PASSWORD (fallback: PROVISION_ADMIN_EMAIL / PROVISION_ADMIN_PASSWORD)
      REVIEWER_EMAIL / REVIEWER_PASSWORD (fallback: PROVISION_REVIEWER_EMAIL / PROVISION_REVIEWER_PASSWORD)
    Safe and repeatable across restarts.
    """
    settings = get_settings()
    is_prod = settings.APP_ENV.strip().lower() == "production"

    admin_email = (os.getenv("ADMIN_EMAIL") or settings.ADMIN_EMAIL or os.getenv("PROVISION_ADMIN_EMAIL") or settings.PROVISION_ADMIN_EMAIL or "").strip()
    admin_pw = (os.getenv("ADMIN_PASSWORD") or settings.ADMIN_PASSWORD or os.getenv("PROVISION_ADMIN_PASSWORD") or settings.PROVISION_ADMIN_PASSWORD or "").strip()
    admin_name = (os.getenv("ADMIN_NAME") or settings.ADMIN_NAME or "ConfiRoute Administrator").strip()

    rev_email = (os.getenv("REVIEWER_EMAIL") or settings.REVIEWER_EMAIL or os.getenv("PROVISION_REVIEWER_EMAIL") or settings.PROVISION_REVIEWER_EMAIL or "").strip()
    rev_pw = (os.getenv("REVIEWER_PASSWORD") or settings.REVIEWER_PASSWORD or os.getenv("PROVISION_REVIEWER_PASSWORD") or settings.PROVISION_REVIEWER_PASSWORD or "").strip()
    rev_name = (os.getenv("REVIEWER_NAME") or settings.REVIEWER_NAME or "Clinical Reviewer").strip()

    if (admin_email and not admin_pw) or (admin_pw and not admin_email):
        logger.warning("Both ADMIN_EMAIL and ADMIN_PASSWORD must be set to provision the initial ADMIN account.")
    if (rev_email and not rev_pw) or (rev_pw and not rev_email):
        logger.warning("Both REVIEWER_EMAIL and REVIEWER_PASSWORD must be set to provision the initial REVIEWER account.")

    summary: dict[str, str] = {}
    if not ((admin_email and admin_pw) or (rev_email and rev_pw)):
        return summary

    db = database.SessionLocal()
    try:
        if admin_email and admin_pw:
            u = ensure_provisioned_account(
                db,
                name=admin_name,
                email=admin_email,
                password=admin_pw,
                role="ADMIN",
                is_production=is_prod,
            )
            if u:
                summary["admin"] = u.email
        if rev_email and rev_pw:
            u = ensure_provisioned_account(
                db,
                name=rev_name,
                email=rev_email,
                password=rev_pw,
                role="REVIEWER",
                is_production=is_prod,
            )
            if u:
                summary["reviewer"] = u.email
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

    return summary
