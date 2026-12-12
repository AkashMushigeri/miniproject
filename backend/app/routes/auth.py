"""Authentication, role-verified portal login, password change, and reset routes."""

from datetime import datetime, timezone
import hashlib
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.config import (
    FIXED_ADMIN_EMAIL,
    FIXED_PRIVILEGED_EMAILS,
    FIXED_REVIEWER_EMAIL,
    FIXED_USER_EMAIL,
    get_settings,
)
from backend.app.database import get_db
from backend.app.models.user import PasswordResetToken, RevokedToken, User
from backend.app.schemas import (
    ChangePasswordRequest,
    PasswordResetConfirmRequest,
    TokenResponse,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
)
from backend.app.security import (
    bearer_scheme,
    create_access_token,
    decode_access_token,
    get_current_user,
    hash_password,
    rate_limit_dependency,
    validate_password_strength,
    verify_password,
)
from backend.app.services.audit_service import log_audit

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def to_user_response(u: User) -> UserResponse:
    """Serialize ORM User to public UserResponse (never exposing password hashes)."""
    return UserResponse(
        id=u.id,
        name=u.name,
        email=u.email,
        role=u.role,
        is_active=bool(u.is_active),
        must_change_password=bool(getattr(u, "must_change_password", False)),
        last_login_at=u.last_login_at.isoformat() if getattr(u, "last_login_at", None) else None,
        created_at=u.created_at.isoformat(),
    )


def hash_reset_token(raw_token: str) -> str:
    """Return SHA-256 hex digest for storing one-time password reset tokens."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit_dependency("auth", max_per_minute=20))],
)
def register(payload: UserRegisterRequest, db: Session = Depends(get_db)):
    """Public registration always creates a standard USER account."""
    name_clean = " ".join(payload.name.split())
    if len(name_clean) < 2:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Full name must contain at least 2 characters.",
        )

    email_norm = payload.email.strip().lower()
    if email_norm in FIXED_PRIVILEGED_EMAILS:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    existing = db.query(User).filter(func.lower(User.email) == email_norm).first()
    if existing is not None or email_norm == FIXED_USER_EMAIL:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    pw_err = validate_password_strength(payload.password, min_length=8)
    if pw_err:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=pw_err)

    now = datetime.now(timezone.utc)
    user = User(
        name=name_clean,
        email=email_norm,
        password_hash=hash_password(payload.password),
        role="USER",  # Always force USER for public registration
        is_active=True,
        must_change_password=False,
        last_login_at=now,
        created_at=now,
    )
    db.add(user)
    try:
        db.flush()
        log_audit(db, user.id, "auth.register", entity_id=user.id, metadata={"role": "USER"})
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        ) from exc
    db.refresh(user)

    token, _, _ = create_access_token(user)
    settings = get_settings()
    return TokenResponse(
        access_token=token,
        expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        user=to_user_response(user),
    )


@router.post(
    "/login",
    response_model=TokenResponse,
    dependencies=[Depends(rate_limit_dependency("auth", max_per_minute=25))],
)
def login(payload: UserLoginRequest, db: Session = Depends(get_db)):
    """Authenticate an existing user, verify portal role authorization, and issue an expiring JWT."""
    email_norm = payload.email.strip().lower()
    user = db.query(User).filter(func.lower(User.email) == email_norm).first()
    if user is None or not verify_password(payload.password, user.password_hash):
        log_audit(db, user.id if user else None, "auth.login_failed", metadata={"email": email_norm})
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if not user.is_active:
        log_audit(db, user.id, "auth.login_blocked_inactive", entity_id=user.id)
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated. Contact an administrator.",
        )

    role_upper = user.role.upper()
    if (role_upper == "ADMIN" and email_norm != FIXED_ADMIN_EMAIL) or (
        role_upper == "REVIEWER" and email_norm != FIXED_REVIEWER_EMAIL
    ):
        log_audit(
            db,
            user.id,
            "auth.nonfixed_privileged_login_blocked",
            entity_id=user.id,
            metadata={"email": email_norm, "role": role_upper},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Privileged portal access is restricted to fixed system accounts.",
        )

    if payload.portal == "REVIEWER" and role_upper not in ("REVIEWER", "ADMIN"):
        log_audit(
            db,
            user.id,
            "auth.portal_denied",
            entity_id=user.id,
            metadata={"portal": "REVIEWER", "actual_role": role_upper},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied. Reviewer or Administrator privileges are required for the Reviewer Portal.",
        )
    if payload.portal == "ADMIN" and role_upper != "ADMIN":
        log_audit(
            db,
            user.id,
            "auth.portal_denied",
            entity_id=user.id,
            metadata={"portal": "ADMIN", "actual_role": role_upper},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied. Administrator privileges are required for the Admin Portal.",
        )

    now = datetime.now(timezone.utc)
    user.last_login_at = now
    token, _, _ = create_access_token(user)
    log_audit(
        db,
        user.id,
        "auth.login",
        entity_id=user.id,
        metadata={"portal": payload.portal or "DEFAULT", "role": role_upper},
    )
    db.commit()
    db.refresh(user)
    settings = get_settings()
    return TokenResponse(
        access_token=token,
        expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        user=to_user_response(user),
    )


@router.post("/logout")
def logout(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Revoke the active JWT token server-side."""
    if credentials and credentials.credentials:
        payload = decode_access_token(credentials.credentials)
        jti = payload.get("jti")
        exp_ts = payload.get("exp")
        now = datetime.now(timezone.utc)
        # Opportunistically prune already-expired revocation rows
        db.query(RevokedToken).filter(RevokedToken.expires_at < now).delete(synchronize_session=False)
        if jti:
            exists = db.query(RevokedToken).filter(RevokedToken.jti == jti).first()
            if exists is None:
                exp_dt = datetime.fromtimestamp(exp_ts, tz=timezone.utc) if exp_ts else now
                db.add(RevokedToken(jti=jti, expires_at=exp_dt))
    log_audit(db, current_user.id, "auth.logout", entity_id=current_user.id)
    db.commit()
    return {"message": "Logged out successfully."}


@router.get("/me", response_model=UserResponse)
def me(current_user: User = Depends(get_current_user)):
    """Return the authenticated user's profile."""
    return to_user_response(current_user)


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Allow an authenticated USER to change their own password; fixed REVIEWER/ADMIN credentials cannot change."""
    if (
        current_user.email.strip().lower() in FIXED_PRIVILEGED_EMAILS
        or current_user.role.strip().upper() in ("REVIEWER", "ADMIN")
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Fixed reviewer and admin credentials cannot be changed.",
        )
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Current password is incorrect.",
        )
    if payload.current_password == payload.new_password:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="New password must be different from your current password.",
        )
    err = validate_password_strength(payload.new_password, min_length=8)
    if err:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=err)

    now = datetime.now(timezone.utc)
    current_user.password_hash = hash_password(payload.new_password)
    current_user.must_change_password = False
    current_user.updated_at = now
    log_audit(db, current_user.id, "auth.change_password", entity_id=current_user.id)
    db.commit()
    return {"message": "Password updated successfully."}


@router.post(
    "/reset-password/confirm",
    dependencies=[Depends(rate_limit_dependency("auth_reset", max_per_minute=15))],
)
def confirm_password_reset(
    payload: PasswordResetConfirmRequest,
    db: Session = Depends(get_db),
):
    """Complete a password reset using a valid single-use reset token."""
    err = validate_password_strength(payload.new_password, min_length=8)
    if err:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=err)

    token_h = hash_reset_token(payload.token.strip())
    record = db.query(PasswordResetToken).filter(PasswordResetToken.token_hash == token_h).first()
    now = datetime.now(timezone.utc)
    if record is None or record.used_at is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or already-used password reset token.",
        )
    expires_at = record.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at < now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password reset token has expired. Ask an administrator for a new reset link.",
        )

    user = db.query(User).filter(User.id == record.user_id).first()
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Target account is unavailable or inactive.",
        )
    if (
        user.email.strip().lower() in FIXED_PRIVILEGED_EMAILS
        or user.role.strip().upper() in ("REVIEWER", "ADMIN")
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Fixed reviewer and admin credentials cannot be changed.",
        )

    user.password_hash = hash_password(payload.new_password)
    user.must_change_password = False
    user.updated_at = now
    record.used_at = now
    log_audit(db, user.id, "auth.password_reset_completed", entity_id=user.id)
    db.commit()
    return {"message": "Password has been reset successfully. You can now sign in."}
