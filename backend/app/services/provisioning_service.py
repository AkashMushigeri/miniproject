"""Repeatable, idempotent fixed ADMIN and REVIEWER provisioning from environment variables."""

from __future__ import annotations

from datetime import datetime, timezone
import logging
import os

from sqlalchemy.orm import Session

from backend.app import database
from backend.app.config import get_settings
from backend.app.models.user import User
from backend.app.security.passwords import (
    hash_password,
    validate_password_strength,
    verify_password,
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
) -> User | None:
    """
    Idempotently create or update a fixed ADMIN or REVIEWER account.
    - Never creates duplicate accounts.
    - Safely updates password hash (Argon2id), role, and active status if the account already exists.
    - Demotes any other accounts holding the same privileged role so only one fixed account exists per role.
    """
    email_norm = (email or "").strip().lower()
    pw = (password or "").strip()
    role_upper = role.strip().upper()
    if not email_norm or not pw:
        return None
    if "@" not in email_norm:
        raise ValueError(f"Invalid {role_upper} email address configured: {email}")

    err = validate_password_strength(pw, min_length=8)
    if err:
        raise ValueError(f"{role_upper} password rejected: {err}")

    now = datetime.now(timezone.utc)

    # Enforce strict single-account policy: demote any other account holding this privileged role
    other_holders = (
        db.query(User)
        .filter(User.role == role_upper, User.email != email_norm)
        .all()
    )
    for other in other_holders:
        other.role = "USER"
        other.updated_at = now
        log_audit(
            db,
            other.id,
            "provision.demote_extra_privileged",
            entity_id=other.id,
            metadata={"previous_role": role_upper, "new_role": "USER", "email": other.email},
        )
        logger.info("Demoted extra %s account to USER: %s", role_upper, other.email)

    existing = db.query(User).filter(User.email == email_norm).first()
    if existing is not None:
        changed = False
        if existing.role.upper() != role_upper:
            existing.role = role_upper
            changed = True
        if not existing.is_active:
            existing.is_active = True
            changed = True
        if existing.must_change_password:
            existing.must_change_password = False
            changed = True
        if not verify_password(pw, existing.password_hash):
            existing.password_hash = hash_password(pw)
            changed = True
        if changed:
            existing.updated_at = now
            log_audit(
                db,
                existing.id,
                "provision.startup_update_user",
                entity_id=existing.id,
                metadata={"role": role_upper, "email": email_norm},
            )
            logger.info("Updated fixed %s account: %s", role_upper, email_norm)
        return existing

    user = User(
        name=(name or role_upper.title()).strip(),
        email=email_norm,
        password_hash=hash_password(pw),
        role=role_upper,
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
        metadata={"role": role_upper, "email": email_norm},
    )
    logger.info("Provisioned fixed %s account: %s", role_upper, email_norm)
    return user


def provision_initial_accounts() -> dict[str, str]:
    """
    Provision the fixed ADMIN and REVIEWER accounts from backend environment variables:
      ADMIN_EMAIL / ADMIN_PASSWORD (fallback: PROVISION_ADMIN_EMAIL / PROVISION_ADMIN_PASSWORD)
      REVIEWER_EMAIL / REVIEWER_PASSWORD (fallback: PROVISION_REVIEWER_EMAIL / PROVISION_REVIEWER_PASSWORD)
    Safe and repeatable across server restarts.
    """
    settings = get_settings()

    admin_email = (os.getenv("ADMIN_EMAIL") or settings.ADMIN_EMAIL or os.getenv("PROVISION_ADMIN_EMAIL") or settings.PROVISION_ADMIN_EMAIL or "").strip()
    admin_pw = (os.getenv("ADMIN_PASSWORD") or settings.ADMIN_PASSWORD or os.getenv("PROVISION_ADMIN_PASSWORD") or settings.PROVISION_ADMIN_PASSWORD or "").strip()
    admin_name = (os.getenv("ADMIN_NAME") or settings.ADMIN_NAME or "ConfiRoute Administrator").strip()

    rev_email = (os.getenv("REVIEWER_EMAIL") or settings.REVIEWER_EMAIL or os.getenv("PROVISION_REVIEWER_EMAIL") or settings.PROVISION_REVIEWER_EMAIL or "").strip()
    rev_pw = (os.getenv("REVIEWER_PASSWORD") or settings.REVIEWER_PASSWORD or os.getenv("PROVISION_REVIEWER_PASSWORD") or settings.PROVISION_REVIEWER_PASSWORD or "").strip()
    rev_name = (os.getenv("REVIEWER_NAME") or settings.REVIEWER_NAME or "Clinical Reviewer").strip()

    if (admin_email and not admin_pw) or (admin_pw and not admin_email):
        logger.warning("Both ADMIN_EMAIL and ADMIN_PASSWORD must be set to provision the fixed ADMIN account.")
    if (rev_email and not rev_pw) or (rev_pw and not rev_email):
        logger.warning("Both REVIEWER_EMAIL and REVIEWER_PASSWORD must be set to provision the fixed REVIEWER account.")

    if admin_email and rev_email and admin_email.lower() == rev_email.lower():
        raise ValueError("ADMIN_EMAIL and REVIEWER_EMAIL must be distinct email addresses.")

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
