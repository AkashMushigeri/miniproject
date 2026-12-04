"""Authentication and user profile routes."""

from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from backend.app.config import get_settings
from backend.app.database import get_db
from backend.app.models.user import RevokedToken, User
from backend.app.schemas import TokenResponse, UserLoginRequest, UserRegisterRequest, UserResponse
from backend.app.security import (
    bearer_scheme,
    create_access_token,
    decode_access_token,
    get_current_user,
    hash_password,
    rate_limit_dependency,
    verify_password,
)
from backend.app.services.audit_service import log_audit

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def _to_user_response(u: User) -> UserResponse:
    return UserResponse(
        id=u.id,
        name=u.name,
        email=u.email,
        role=u.role,
        is_active=bool(u.is_active),
        created_at=u.created_at.isoformat(),
    )


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit_dependency("auth", max_per_minute=20))],
)
def register(payload: UserRegisterRequest, db: Session = Depends(get_db)):
    """Public registration always creates a standard USER account."""
    email_norm = payload.email.strip().lower()
    existing = db.query(User).filter(User.email == email_norm).first()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user = User(
        name=payload.name.strip(),
        email=email_norm,
        password_hash=hash_password(payload.password),
        role="USER",  # Always force USER for public registration
        is_active=True,
    )
    db.add(user)
    db.flush()
    log_audit(db, user.id, "auth.register", entity_id=user.id, metadata={"role": "USER"})
    db.commit()
    db.refresh(user)

    token, _, _ = create_access_token(user)
    settings = get_settings()
    return TokenResponse(
        access_token=token,
        expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        user=_to_user_response(user),
    )


@router.post(
    "/login",
    response_model=TokenResponse,
    dependencies=[Depends(rate_limit_dependency("auth", max_per_minute=25))],
)
def login(payload: UserLoginRequest, db: Session = Depends(get_db)):
    """Authenticate an existing user and issue an expiring JWT."""
    email_norm = payload.email.strip().lower()
    user = db.query(User).filter(User.email == email_norm).first()
    if user is None or not verify_password(payload.password, user.password_hash):
        log_audit(db, user.id if user else None, "auth.login_failed", metadata={"email": email_norm})
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is disabled.")

    token, _, _ = create_access_token(user)
    log_audit(db, user.id, "auth.login", entity_id=user.id)
    db.commit()
    settings = get_settings()
    return TokenResponse(
        access_token=token,
        expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        user=_to_user_response(user),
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
        if jti:
            exists = db.query(RevokedToken).filter(RevokedToken.jti == jti).first()
            if exists is None:
                exp_dt = datetime.fromtimestamp(exp_ts, tz=timezone.utc) if exp_ts else datetime.now(timezone.utc)
                db.add(RevokedToken(jti=jti, expires_at=exp_dt))
    log_audit(db, current_user.id, "auth.logout", entity_id=current_user.id)
    db.commit()
    return {"message": "Logged out successfully."}


@router.get("/me", response_model=UserResponse)
def me(current_user: User = Depends(get_current_user)):
    """Return the authenticated user's profile."""
    return _to_user_response(current_user)
