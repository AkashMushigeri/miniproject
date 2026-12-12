"""Admin portal routes: user management, reviewer monitoring, analytics, audit logs, and system health."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone
import json
import math
import secrets
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from backend.app.config import (
    FIXED_PRIVILEGED_EMAILS,
    FIXED_SYSTEM_EMAILS,
    get_settings,
)
from backend.app.database import SCHEMA_VERSION, engine, get_db
from backend.app.models.audit import AuditLog, Setting
from backend.app.models.case import Case, ModelPrediction, Review, ReviewAssignment
from backend.app.models.user import PasswordResetToken, RevokedToken, User
from backend.app.routes.auth import hash_reset_token, to_user_response
from backend.app.schemas import (
    AdminAssignCaseRequest,
    AdminCreateUserRequest,
    AdminCreateUserResponse,
    AdminPasswordResetRequest,
    AdminPasswordResetResponse,
    AdminReviewersResponse,
    AdminUserDetailResponse,
    AdminUserListResponse,
    AuditLogItem,
    AuditLogListResponse,
    CaseResponse,
    ReviewerStatsItem,
    ReviewQueuePageResponse,
    RoleUpdateRequest,
    UserResponse,
    UserStatusUpdateRequest,
)
from backend.app.security import hash_password, require_roles, validate_password_strength
from backend.app.services.audit_service import log_audit
from backend.app.services.model_service import get_model_bundle, serialize_case

router = APIRouter(prefix="/api/admin", tags=["Admin Portal"])


def _active_admin_count(db: Session) -> int:
    return db.query(User).filter(User.role == "ADMIN", User.is_active.is_(True)).count()


def _user_detail(db: Session, u: User) -> AdminUserDetailResponse:
    total_cases = db.query(Case).filter(Case.user_id == u.id).count()
    pending_cases = db.query(Case).filter(Case.user_id == u.id, Case.status.in_(["pending", "under_review"])).count()
    total_reviews = db.query(Review).filter(Review.reviewer_id == u.id).count()
    return AdminUserDetailResponse(
        id=u.id,
        name=u.name,
        email=u.email,
        role=u.role,
        is_active=bool(u.is_active),
        must_change_password=bool(getattr(u, "must_change_password", False)),
        last_login_at=u.last_login_at.isoformat() if u.last_login_at else None,
        created_at=u.created_at.isoformat(),
        total_cases=total_cases,
        pending_cases=pending_cases,
        total_reviews=total_reviews,
    )


@router.get("/users", response_model=list[UserResponse])
def list_users(
    search: str = Query(default=""),
    role: str = Query(default="all"),
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    """List users for ADMIN role management (backward-compatible array endpoint with optional filters)."""
    q = db.query(User)
    r_filter = (role or "all").strip().upper()
    if r_filter in ("USER", "REVIEWER", "ADMIN"):
        q = q.filter(User.role == r_filter)
    users = q.order_by(User.id.asc()).all()
    s = search.strip().lower()
    if s:
        users = [u for u in users if s in u.name.lower() or s in u.email.lower()]
    return [to_user_response(u) for u in users]


@router.get("/users/directory", response_model=AdminUserListResponse)
def list_users_directory(
    search: str = Query(default=""),
    role: str = Query(default="all"),
    status_filter: str = Query(default="all", alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=15, ge=1, le=100),
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    """Paginated & searchable user directory with case and review counts."""
    q = db.query(User)
    r_filter = (role or "all").strip().upper()
    if r_filter in ("USER", "REVIEWER", "ADMIN"):
        q = q.filter(User.role == r_filter)
    st = (status_filter or "all").strip().lower()
    if st == "active":
        q = q.filter(User.is_active.is_(True))
    elif st == "inactive":
        q = q.filter(User.is_active.is_(False))

    users = q.order_by(User.id.asc()).all()
    s = search.strip().lower()
    if s:
        users = [u for u in users if s in u.name.lower() or s in u.email.lower() or str(u.id) == s]

    total = len(users)
    total_pages = max(1, math.ceil(total / page_size))
    start = (page - 1) * page_size
    items = [_user_detail(db, u) for u in users[start : start + page_size]]
    return AdminUserListResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get("/users/{user_id}", response_model=AdminUserDetailResponse)
def get_user_detail(
    user_id: int,
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    """Return detailed account info for a single user."""
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    return _user_detail(db, user)


@router.post("/users", response_model=AdminCreateUserResponse, status_code=status.HTTP_201_CREATED)
def create_user_account(
    payload: AdminCreateUserRequest,
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    """
    Create a standard USER account as an authorized administrator.
    Additional REVIEWER or ADMIN accounts are strictly prohibited by policy.
    """
    requested_role = payload.role.strip().upper()
    email_norm = payload.email.strip().lower()
    if requested_role != "USER":
        log_audit(
            db,
            current_user.id,
            "admin.create_privileged_user_blocked",
            metadata={"email": email_norm, "requested_role": requested_role},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Additional REVIEWER or ADMIN accounts cannot be created. Reviewer and Admin accounts are fixed.",
        )

    name_clean = " ".join(payload.name.split())
    if len(name_clean) < 2:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Full name must contain at least 2 characters.",
        )

    if (
        email_norm in FIXED_SYSTEM_EMAILS
        or db.query(User).filter(func.lower(User.email) == email_norm).first() is not None
    ):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists.")

    now = datetime.now(timezone.utc)
    raw_reset_token: str | None = None
    reset_expires_at: datetime | None = None

    if payload.password:
        err = validate_password_strength(payload.password, min_length=10)
        if err:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=err)
        pw_hash = hash_password(payload.password)
        must_change = True
        msg = "USER account created. User will be prompted to update their initial password after sign-in."
    else:
        # Never return plaintext random password; issue a secure single-use onboarding reset token
        pw_hash = hash_password(secrets.token_urlsafe(32))
        must_change = True
        raw_reset_token = secrets.token_urlsafe(32)
        reset_expires_at = now + timedelta(hours=24)
        msg = "USER account created. Share the one-time password setup token securely with the user (valid for 24 hours)."

    user = User(
        name=name_clean,
        email=email_norm,
        password_hash=pw_hash,
        role="USER",
        is_active=True,
        must_change_password=must_change,
        created_at=now,
        updated_at=now,
    )
    db.add(user)
    try:
        db.flush()

        if raw_reset_token and reset_expires_at:
            db.add(
                PasswordResetToken(
                    user_id=user.id,
                    token_hash=hash_reset_token(raw_reset_token),
                    expires_at=reset_expires_at,
                    created_at=now,
                    created_by_id=current_user.id,
                )
            )

        log_audit(
            db,
            current_user.id,
            "admin.create_user",
            entity_id=user.id,
            metadata={"email": email_norm, "role": "USER", "via_reset_token": raw_reset_token is not None},
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        ) from exc
    db.refresh(user)

    return AdminCreateUserResponse(
        user=to_user_response(user),
        reset_token=raw_reset_token,
        reset_expires_at=reset_expires_at.isoformat() if reset_expires_at else None,
        message=msg,
    )


@router.patch("/users/{user_id}/role", response_model=UserResponse)
def update_user_role(
    user_id: int,
    payload: RoleUpdateRequest,
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    """Reject role modifications; REVIEWER and ADMIN accounts are fixed and registered users remain USER."""
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    if user.id == current_user.id and payload.role != "ADMIN":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot demote your own active administrator account.",
        )

    log_audit(
        db,
        current_user.id,
        "admin.role_change_blocked",
        entity_id=user.id,
        metadata={"current_role": user.role, "requested_role": payload.role, "target_email": user.email},
    )
    db.commit()
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Role modification is disabled. Reviewer and Admin accounts are fixed, and all registered users remain USER.",
    )


@router.patch("/users/{user_id}/status", response_model=UserResponse)
def update_user_status(
    user_id: int,
    payload: UserStatusUpdateRequest,
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    """Activate or deactivate a standard user account while protecting fixed system accounts."""
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    if not payload.is_active:
        if user.id == current_user.id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="You cannot deactivate your own active administrator account.",
            )
        if user.role == "ADMIN" and user.is_active and _active_admin_count(db) <= 1:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot deactivate the last active administrator.",
            )
        if (
            user.email.strip().lower() in FIXED_SYSTEM_EMAILS
            or user.role.strip().upper() in ("REVIEWER", "ADMIN")
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Fixed system accounts cannot be deactivated.",
            )

    user.is_active = payload.is_active
    user.updated_at = datetime.now(timezone.utc)
    log_audit(
        db,
        current_user.id,
        "admin.update_status",
        entity_id=user.id,
        metadata={"is_active": payload.is_active, "target_email": user.email},
    )
    db.commit()
    db.refresh(user)
    return to_user_response(user)


@router.post("/users/{user_id}/reset-password", response_model=AdminPasswordResetResponse)
def admin_reset_user_password(
    user_id: int,
    payload: AdminPasswordResetRequest,
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    """
    Initiate a secure password reset for an account.
    Either sets an admin-supplied temporary strong password (with must_change_password=True)
    or generates a single-use SHA-256-hashed password reset token valid for 24 hours.
    """
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    if (
        user.email.strip().lower() in FIXED_PRIVILEGED_EMAILS
        or user.role.strip().upper() in ("REVIEWER", "ADMIN")
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Fixed reviewer and admin credentials cannot be changed.",
        )

    now = datetime.now(timezone.utc)
    if payload.new_password:
        err = validate_password_strength(payload.new_password, min_length=10)
        if err:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=err)
        user.password_hash = hash_password(payload.new_password)
        user.must_change_password = True
        user.updated_at = now
        log_audit(db, current_user.id, "admin.reset_password_direct", entity_id=user.id)
        db.commit()
        return AdminPasswordResetResponse(
            message="Temporary password set. The user will be prompted to change it after signing in.",
        )

    # Invalidate previous unused reset tokens for this user
    db.query(PasswordResetToken).filter(
        PasswordResetToken.user_id == user.id,
        PasswordResetToken.used_at.is_(None),
    ).update({"used_at": now})

    raw_token = secrets.token_urlsafe(32)
    expires_at = now + timedelta(hours=24)
    db.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=hash_reset_token(raw_token),
            expires_at=expires_at,
            created_at=now,
            created_by_id=current_user.id,
        )
    )
    user.must_change_password = True
    user.updated_at = now
    log_audit(db, current_user.id, "admin.reset_password_token_issued", entity_id=user.id)
    db.commit()
    return AdminPasswordResetResponse(
        message="One-time password reset token generated (valid for 24 hours).",
        reset_token=raw_token,
        expires_at=expires_at.isoformat(),
    )


@router.get("/reviewers", response_model=AdminReviewersResponse)
def list_reviewers_and_activity(
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    """Return all REVIEWER and ADMIN accounts with review workload and performance metrics."""
    staff = (
        db.query(User)
        .filter(User.role.in_(["REVIEWER", "ADMIN"]))
        .order_by(User.role.desc(), User.id.asc())
        .all()
    )
    all_reviews = db.query(Review).options(joinedload(Review.case)).all()
    open_cases = db.query(Case).filter(Case.status.in_(["pending", "under_review"])).all()

    reviews_by_uid: dict[int, list[Review]] = defaultdict(list)
    for r in all_reviews:
        reviews_by_uid[r.reviewer_id].append(r)

    claimed_by_uid: dict[int, int] = defaultdict(int)
    for c in open_cases:
        if c.status == "under_review" and c.claimed_by_id is not None:
            claimed_by_uid[c.claimed_by_id] += 1

    items: list[ReviewerStatsItem] = []
    for u in staff:
        revs = reviews_by_uid.get(u.id, [])
        approved = sum(1 for r in revs if r.decision == "approve")
        corrected = sum(1 for r in revs if r.decision == "edit")
        rejected = sum(1 for r in revs if r.decision == "reject")

        turnarounds: list[float] = []
        last_rev_dt: datetime | None = None
        for r in revs:
            if last_rev_dt is None or r.reviewed_at > last_rev_dt:
                last_rev_dt = r.reviewed_at
            if r.case and r.case.created_at and r.reviewed_at:
                c_at = r.case.created_at
                r_at = r.reviewed_at
                if c_at.tzinfo is None:
                    c_at = c_at.replace(tzinfo=timezone.utc)
                if r_at.tzinfo is None:
                    r_at = r_at.replace(tzinfo=timezone.utc)
                diff_min = max(0.0, (r_at - c_at).total_seconds() / 60.0)
                turnarounds.append(diff_min)

        avg_turn = round(sum(turnarounds) / len(turnarounds), 1) if turnarounds else None
        items.append(
            ReviewerStatsItem(
                id=u.id,
                name=u.name,
                email=u.email,
                role=u.role,
                is_active=bool(u.is_active),
                last_login_at=u.last_login_at.isoformat() if u.last_login_at else None,
                currently_under_review=claimed_by_uid.get(u.id, 0),
                total_reviewed=len(revs),
                approved=approved,
                corrected=corrected,
                rejected=rejected,
                avg_turnaround_minutes=avg_turn,
                last_reviewed_at=last_rev_dt.isoformat() if last_rev_dt else None,
            )
        )

    waiting_unclaimed = sum(1 for c in open_cases if c.status == "pending")
    under_review_count = sum(1 for c in open_cases if c.status == "under_review")
    return AdminReviewersResponse(
        reviewers=items,
        summary={
            "total_reviewers": sum(1 for u in staff if u.role == "REVIEWER"),
            "active_reviewers": sum(1 for u in staff if u.role == "REVIEWER" and u.is_active),
            "pending_unclaimed": waiting_unclaimed,
            "under_review": under_review_count,
            "total_completed": len(all_reviews),
        },
    )


@router.get("/analytics")
def admin_system_analytics(
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    """System-wide analytics: users, routing tiers, review outcomes, confidence histogram, and daily/monthly usage."""
    users = db.query(User).all()
    cases = db.query(Case).options(joinedload(Case.predictions), joinedload(Case.review)).all()
    reviews = db.query(Review).all()

    total_users = len(users)
    active_users = sum(1 for u in users if u.is_active)
    by_role = {
        "USER": sum(1 for u in users if u.role == "USER"),
        "REVIEWER": sum(1 for u in users if u.role == "REVIEWER"),
        "ADMIN": sum(1 for u in users if u.role == "ADMIN"),
    }

    total_q = len(cases)
    tier1_direct = sum(1 for c in cases if c.route == "direct")
    tier2_verified = sum(1 for c in cases if c.route == "tier2")
    tier3_human = sum(1 for c in cases if c.route == "human")
    risk_flagged = sum(1 for c in cases if c.risk_flag)

    pending_waiting = sum(1 for c in cases if c.status == "pending")
    under_review = sum(1 for c in cases if c.status == "under_review")
    completed_reviews = len(reviews)
    approved = sum(1 for r in reviews if r.decision == "approve")
    corrected = sum(1 for r in reviews if r.decision == "edit")
    rejected = sum(1 for r in reviews if r.decision == "reject")

    bins = [{"bin": f"{i/10:.1f}-{(i+1)/10:.1f}", "count": 0} for i in range(10)]
    by_subject: dict[str, dict] = {}
    daily_map: dict[str, dict] = defaultdict(lambda: {"date": "", "total": 0, "direct": 0, "tier2": 0, "human": 0})
    monthly_map: dict[str, dict] = defaultdict(lambda: {"month": "", "total": 0, "direct": 0, "tier2": 0, "human": 0})

    score_sum = 0.0
    score_n = 0
    for c in cases:
        t1 = next((p for p in c.predictions if p.tier == 1), None)
        conf = float(t1.confidence) if t1 else 0.0
        score_sum += conf
        score_n += 1
        idx = min(9, max(0, int(conf * 10)))
        bins[idx]["count"] += 1

        subj = by_subject.setdefault(
            c.subject,
            {"subject": c.subject, "total": 0, "direct": 0, "tier2": 0, "human": 0, "avg_score": 0.0},
        )
        subj["total"] += 1
        subj[c.route] = subj.get(c.route, 0) + 1
        subj["avg_score"] += conf

        dt = c.created_at
        if dt:
            d_key = dt.strftime("%Y-%m-%d")
            m_key = dt.strftime("%Y-%m")
            daily_map[d_key]["date"] = d_key
            daily_map[d_key]["total"] += 1
            daily_map[d_key][c.route] += 1

            monthly_map[m_key]["month"] = m_key
            monthly_map[m_key]["total"] += 1
            monthly_map[m_key][c.route] += 1

    for s in by_subject.values():
        s["avg_score"] = round(s["avg_score"] / s["total"], 4) if s["total"] else 0.0

    daily_usage = [daily_map[k] for k in sorted(daily_map.keys())[-30:]]
    monthly_usage = [monthly_map[k] for k in sorted(monthly_map.keys())[-12:]]

    return {
        "users": {
            "total": total_users,
            "active": active_users,
            "inactive": total_users - active_users,
            "by_role": by_role,
        },
        "questions": {
            "total": total_q,
            "tier1_direct": tier1_direct,
            "tier2_verified": tier2_verified,
            "tier3_human": tier3_human,
            "risk_flagged": risk_flagged,
            "average_confidence": round(score_sum / score_n, 4) if score_n else 0.0,
        },
        "reviews": {
            "total_pending": pending_waiting + under_review,
            "waiting": pending_waiting,
            "under_review": under_review,
            "total_completed": completed_reviews,
            "approved": approved,
            "corrected": corrected,
            "rejected": rejected,
        },
        "confidence_histogram": bins,
        "subject_breakdown": list(by_subject.values()),
        "daily_usage": daily_usage,
        "monthly_usage": monthly_usage,
    }


@router.get("/cases", response_model=ReviewQueuePageResponse)
def admin_list_all_cases(
    route_filter: str = Query(default="all", alias="route"),
    status_filter: str = Query(default="all", alias="status"),
    subject: str = Query(default=""),
    reviewer_id: int | None = Query(default=None),
    search: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=15, ge=1, le=100),
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    """Paginated administrative view of ALL chatbot queries across all users, routes, and review states."""
    q = db.query(Case).options(
        joinedload(Case.predictions),
        joinedload(Case.review).joinedload(Review.reviewer),
        joinedload(Case.user),
        joinedload(Case.claimed_by),
        joinedload(Case.assigned_by),
    )

    rf = (route_filter or "all").strip().lower()
    if rf in ("direct", "tier2", "human"):
        q = q.filter(Case.route == rf)

    sf = (status_filter or "all").strip().lower()
    if sf in ("answered", "pending", "under_review", "resolved"):
        q = q.filter(Case.status == sf)
    elif sf == "open":
        q = q.filter(Case.status.in_(["pending", "under_review"]))

    subj = subject.strip()
    if subj and subj.lower() != "all":
        q = q.filter(Case.subject == subj)

    if reviewer_id is not None:
        q = q.filter(Case.claimed_by_id == reviewer_id)

    rows = q.order_by(Case.created_at.desc(), Case.id.desc()).all()

    s = search.strip().lower()
    if s:
        rows = [
            c
            for c in rows
            if s in c.question.lower()
            or s in c.subject.lower()
            or str(c.id) == s
            or (c.user is not None and (s in c.user.name.lower() or s in c.user.email.lower()))
            or (c.claimed_by is not None and s in c.claimed_by.name.lower())
        ]

    total = len(rows)
    total_pages = max(1, math.ceil(total / page_size))
    start = (page - 1) * page_size
    items = [serialize_case(c, viewer_role="ADMIN") for c in rows[start : start + page_size]]
    return ReviewQueuePageResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.post("/cases/{case_id}/assign", response_model=CaseResponse)
def admin_assign_case(
    case_id: int,
    payload: AdminAssignCaseRequest,
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    """Assign or reassign a query to an active REVIEWER or ADMIN account."""
    case = (
        db.query(Case)
        .options(
            joinedload(Case.predictions),
            joinedload(Case.review).joinedload(Review.reviewer),
            joinedload(Case.user),
            joinedload(Case.claimed_by),
            joinedload(Case.assigned_by),
        )
        .filter(Case.id == case_id)
        .first()
    )
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")
    if case.review is not None or case.status == "resolved":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Resolved cases cannot be reassigned.")

    target = db.query(User).filter(User.id == payload.reviewer_id).first()
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target reviewer not found.")
    if not target.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Target reviewer account is deactivated.")
    if target.role.upper() not in ("REVIEWER", "ADMIN"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only active REVIEWER or ADMIN accounts can be assigned review cases.",
        )

    now = datetime.now(timezone.utc)
    is_reassign = case.claimed_by_id is not None and case.claimed_by_id != target.id
    assignment_type = "admin_reassign" if is_reassign else "admin_assign"

    case.route = "human"
    case.status = "under_review"
    case.final_answer = None
    case.claimed_by_id = target.id
    case.claimed_at = now
    case.assigned_by_id = current_user.id
    case.assigned_at = now
    case.updated_at = now

    note_clean = (payload.note or "").strip()
    db.add(
        ReviewAssignment(
            case_id=case.id,
            reviewer_id=target.id,
            assigned_by_id=current_user.id,
            assignment_type=assignment_type,
            note=note_clean or None,
            created_at=now,
        )
    )
    log_audit(
        db,
        current_user.id,
        "admin.assign_case",
        entity_id=case.id,
        metadata={
            "assignment_type": assignment_type,
            "reviewer_id": target.id,
            "reviewer_email": target.email,
            "note": note_clean,
        },
    )
    db.commit()

    updated = (
        db.query(Case)
        .options(
            joinedload(Case.predictions),
            joinedload(Case.review).joinedload(Review.reviewer),
            joinedload(Case.user),
            joinedload(Case.claimed_by),
            joinedload(Case.assigned_by),
        )
        .filter(Case.id == case.id)
        .first()
    )
    return serialize_case(updated, viewer_role="ADMIN")


@router.get("/audit-logs", response_model=AuditLogListResponse)
def list_audit_logs(
    action: str = Query(default=""),
    user_id: int | None = Query(default=None),
    search: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    """Return paginated, filterable audit logs for administrative compliance review."""
    q = db.query(AuditLog).order_by(AuditLog.timestamp.desc(), AuditLog.id.desc())
    if action.strip():
        q = q.filter(AuditLog.action.ilike(f"%{action.strip()}%"))
    if user_id is not None:
        q = q.filter(AuditLog.user_id == user_id)

    rows = q.all()
    user_ids = {r.user_id for r in rows if r.user_id is not None}
    users_map = {u.id: u for u in db.query(User).filter(User.id.in_(user_ids)).all()} if user_ids else {}

    s = search.strip().lower()
    items_all: list[AuditLogItem] = []
    for r in rows:
        actor = users_map.get(r.user_id) if r.user_id is not None else None
        meta = None
        if r.metadata_json:
            try:
                meta = json.loads(r.metadata_json)
            except Exception:
                meta = {"raw": r.metadata_json}

        if s:
            haystack = " ".join(
                [
                    r.action or "",
                    str(r.entity_id or ""),
                    actor.name if actor else "",
                    actor.email if actor else "",
                    r.metadata_json or "",
                ]
            ).lower()
            if s not in haystack:
                continue

        items_all.append(
            AuditLogItem(
                id=r.id,
                user_id=r.user_id,
                actor_name=actor.name if actor else None,
                actor_email=actor.email if actor else None,
                actor_role=actor.role if actor else None,
                action=r.action,
                entity_id=r.entity_id,
                timestamp=r.timestamp.isoformat(),
                metadata=meta,
            )
        )

    total = len(items_all)
    total_pages = max(1, math.ceil(total / page_size))
    start = (page - 1) * page_size
    return AuditLogListResponse(
        items=items_all[start : start + page_size],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get("/system-status")
def admin_system_status(
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    """Detailed backend, database, ML bundle, and security posture status for Admins."""
    settings = get_settings()
    db_ok = True
    db_error = None
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        db_ok = False
        db_error = str(exc)

    bundle = get_model_bundle()
    audit_count = db.query(func.count(AuditLog.id)).scalar() or 0
    revoked_count = db.query(func.count(RevokedToken.id)).scalar() or 0
    setting_rows = {r.setting_key: r.setting_value for r in db.query(Setting).all()}

    return {
        "service": "ConfiRoute API",
        "app_env": settings.APP_ENV,
        "schema_version": setting_rows.get("schema_version", SCHEMA_VERSION),
        "database": {
            "connected": db_ok,
            "dialect": engine.dialect.name,
            "error": db_error,
        },
        "ml_models": {
            "loaded": bundle.loaded,
            "load_error": bundle.load_error,
            "kb_documents": len(bundle.docs) if bundle.loaded else 0,
            "tier1_model": bundle.tier1_art.get("model_name") if bundle.loaded else None,
            "tier2_model": bundle.tier2_art.get("model_name") if bundle.loaded else None,
            "calibrated": bundle.cal_art is not None if bundle.loaded else False,
        },
        "security": {
            "jwt_algorithm": settings.JWT_ALGORITHM,
            "token_expire_minutes": settings.ACCESS_TOKEN_EXPIRE_MINUTES,
            "using_default_dev_jwt_secret": settings.JWT_SECRET_KEY == "dev-only-insecure-change-me-in-env",
            "revoked_tokens_count": int(revoked_count),
            "audit_logs_count": int(audit_count),
        },
    }
