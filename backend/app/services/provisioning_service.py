"""Idempotent startup seeding for the three fixed ConfiRoute accounts."""

from __future__ import annotations

from datetime import datetime, timezone
import logging

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app import database
from backend.app.config import (
    FIXED_ADMIN_EMAIL,
    FIXED_PRIVILEGED_EMAILS,
    FIXED_REVIEWER_EMAIL,
    FIXED_USER_EMAIL,
)
from backend.app.models.user import User
from backend.app.security.passwords import hash_password, verify_password
from backend.app.services.audit_service import log_audit

logger = logging.getLogger(__name__)

FIXED_ACCOUNTS: tuple[tuple[str, str, str, str], ...] = (
    ("Medical Student", FIXED_USER_EMAIL, "StudentPass123!", "USER"),
    ("Clinical Reviewer", FIXED_REVIEWER_EMAIL, "ReviewerPass123!", "REVIEWER"),
    ("ConfiRoute Administrator", FIXED_ADMIN_EMAIL, "AdminPass123!", "ADMIN"),
)


def ensure_provisioned_account(
    db: Session,
    *,
    name: str,
    email: str,
    password: str,
    role: str,
) -> User:
    """
    Idempotently ensure one of the predefined ConfiRoute accounts exists in the database.
    - Uses Argon2id password hashing; never stores plaintext passwords.
    - Never creates duplicate accounts across repeated restarts or deployments.
    - Preserves existing user data and avoids overwriting password hashes or account
      metadata unless the account's credentials/role/status do not match the fixed spec.
    """
    email_norm = (email or "").strip().lower()
    pw = password or ""
    role_upper = role.strip().upper()
    if not email_norm or "@" not in email_norm:
        raise ValueError(f"Invalid {role_upper} email address configured: {email}")

    now = datetime.now(timezone.utc)
    existing = db.query(User).filter(func.lower(User.email) == email_norm).first()
    if existing is None:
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
            metadata={"role": user.role, "email": email_norm},
        )
        logger.info("Seeded fixed %s account: %s", user.role, email_norm)
        return user

    changed = False
    if not verify_password(pw, existing.password_hash):
        existing.password_hash = hash_password(pw)
        changed = True
    if (existing.role or "").strip().upper() != role_upper:
        existing.role = role_upper
        changed = True
    if not existing.is_active:
        existing.is_active = True
        changed = True
    if getattr(existing, "must_change_password", False):
        existing.must_change_password = False
        changed = True

    if changed:
        existing.updated_at = now
        log_audit(
            db,
            existing.id,
            "provision.startup_sync_fixed_user",
            entity_id=existing.id,
            metadata={"role": existing.role, "email": email_norm},
        )
        logger.info("Synchronized fixed %s account state: %s", existing.role, email_norm)

    return existing


def _demote_non_fixed_privileged_accounts(db: Session) -> None:
    """
    Ensure only the fixed REVIEWER and ADMIN accounts hold privileged roles.
    Preserves existing records, cases, reviews, and passwords without deleting rows.
    """
    now = datetime.now(timezone.utc)
    legacy_privileged = (
        db.query(User)
        .filter(
            func.upper(User.role).in_(["REVIEWER", "ADMIN"]),
            func.lower(User.email).notin_(list(FIXED_PRIVILEGED_EMAILS)),
        )
        .all()
    )
    for account in legacy_privileged:
        prev_role = account.role
        account.role = "USER"
        account.updated_at = now
        log_audit(
            db,
            account.id,
            "provision.demote_nonfixed_privileged_user",
            entity_id=account.id,
            metadata={"previous_role": prev_role, "new_role": "USER", "email": account.email},
        )
        logger.warning(
            "Demoted non-fixed privileged account %s (%s -> USER) to enforce fixed-account policy.",
            account.email,
            prev_role,
        )


def provision_initial_accounts() -> dict[str, str]:
    """
    Idempotently seed the exact three fixed ConfiRoute accounts on startup across
    all environments (development, test, and production/Render):
      - USER:     student@confiroute.org
      - REVIEWER: reviewer@confiroute.org
      - ADMIN:    admin@confiroute.org
    """
    db = database.SessionLocal()
    try:
        summary: dict[str, str] = {}
        for name, email, password, role in FIXED_ACCOUNTS:
            user = ensure_provisioned_account(
                db,
                name=name,
                email=email,
                password=password,
                role=role,
            )
            summary[role.lower()] = user.email
        _demote_non_fixed_privileged_accounts(db)
        db.commit()
        return summary
    except IntegrityError:
        db.rollback()
        # Handle concurrent startup worker race idempotently
        db2 = database.SessionLocal()
        try:
            summary = {}
            for name, email, password, role in FIXED_ACCOUNTS:
                user = ensure_provisioned_account(
                    db2,
                    name=name,
                    email=email,
                    password=password,
                    role=role,
                )
                summary[role.lower()] = user.email
            _demote_non_fixed_privileged_accounts(db2)
            db2.commit()
            return summary
        finally:
            db2.close()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
