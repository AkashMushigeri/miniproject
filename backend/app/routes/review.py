"""Human-in-the-loop review queue, claim/under-review workflow, history, and decision routes."""

from datetime import datetime, timezone
import math
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, joinedload

from backend.app.database import get_db
from backend.app.models.case import Case, Review, ReviewAssignment
from backend.app.models.user import User
from backend.app.schemas import (
    CaseResponse,
    ReviewDecisionRequest,
    ReviewHistoryItem,
    ReviewHistoryResponse,
    ReviewQueuePageResponse,
    ReviewStatsResponse,
)
from backend.app.security import require_roles
from backend.app.services.audit_service import log_audit
from backend.app.services.model_service import serialize_case
from ml.safety import assess_safety

router = APIRouter(prefix="/api/review", tags=["Human Review"])


def _review_case_query(db: Session):
    return db.query(Case).options(
        joinedload(Case.predictions),
        joinedload(Case.review).joinedload(Review.reviewer),
        joinedload(Case.user),
        joinedload(Case.claimed_by),
        joinedload(Case.assigned_by),
    )


def _filter_review_cases(
    rows: list[Case],
    status_filter: str = "all",
    subject: str = "",
    band: str = "",
    risk_only: bool = False,
    search: str = "",
) -> list[Case]:
    sf = (status_filter or "all").strip().lower()
    subj = subject.strip().lower()
    bnd = band.strip().lower()
    q = search.strip().lower()

    out: list[Case] = []
    for c in rows:
        if sf == "open" and c.status not in ("pending", "under_review"):
            continue
        elif sf == "pending" and c.status != "pending":
            continue
        elif sf == "under_review" and c.status != "under_review":
            continue
        elif sf == "resolved" and c.status != "resolved":
            continue
        elif sf == "approved" and not (c.status == "resolved" and c.review and c.review.decision == "approve"):
            continue
        elif sf == "corrected" and not (c.status == "resolved" and c.review and c.review.decision == "edit"):
            continue
        elif sf == "rejected" and not (c.status == "resolved" and c.review and c.review.decision == "reject"):
            continue

        if subj and subj != "all" and c.subject.lower() != subj:
            continue
        if bnd and bnd != "all" and c.confidence_band.lower() != bnd:
            continue
        if risk_only and not c.risk_flag:
            continue
        if q:
            matches = (
                q in c.question.lower()
                or q in c.subject.lower()
                or str(c.id) == q
                or (c.user is not None and (q in c.user.name.lower() or q in c.user.email.lower()))
            )
            if not matches:
                continue
        out.append(c)
    return out


@router.get("/queue", response_model=list[CaseResponse])
def get_review_queue(
    status_filter: str = Query(default="all", alias="status"),
    subject: str = Query(default=""),
    search: str = Query(default=""),
    current_user: User = Depends(require_roles("REVIEWER", "ADMIN")),
    db: Session = Depends(get_db),
):
    """Return pending, under-review, and resolved escalated cases for authorized reviewers and admins."""
    rows = (
        _review_case_query(db)
        .filter((Case.status.in_(["pending", "under_review"])) | (Case.route == "human"))
        .order_by(Case.created_at.desc(), Case.id.desc())
        .all()
    )
    filtered = _filter_review_cases(rows, status_filter=status_filter, subject=subject, search=search)
    return [serialize_case(c, viewer_role=current_user.role) for c in filtered]


@router.get("/cases", response_model=ReviewQueuePageResponse)
def get_review_cases_paginated(
    status_filter: str = Query(default="all", alias="status"),
    subject: str = Query(default=""),
    band: str = Query(default=""),
    risk_only: bool = Query(default=False),
    search: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=100),
    current_user: User = Depends(require_roles("REVIEWER", "ADMIN")),
    db: Session = Depends(get_db),
):
    """Paginated and filterable global review queue for REVIEWER and ADMIN portals."""
    rows = (
        _review_case_query(db)
        .filter((Case.status.in_(["pending", "under_review"])) | (Case.route == "human"))
        .order_by(Case.created_at.desc(), Case.id.desc())
        .all()
    )
    filtered = _filter_review_cases(
        rows,
        status_filter=status_filter,
        subject=subject,
        band=band,
        risk_only=risk_only,
        search=search,
    )
    total = len(filtered)
    total_pages = max(1, math.ceil(total / page_size))
    start = (page - 1) * page_size
    items = [serialize_case(c, viewer_role=current_user.role) for c in filtered[start : start + page_size]]
    return ReviewQueuePageResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get("/stats", response_model=ReviewStatsResponse)
def get_review_stats(
    current_user: User = Depends(require_roles("REVIEWER", "ADMIN")),
    db: Session = Depends(get_db),
):
    """Aggregate global and personal reviewer statistics for the Reviewer Dashboard."""
    waiting_unclaimed = db.query(Case).filter(Case.status == "pending").count()
    under_review = db.query(Case).filter(Case.status == "under_review").count()
    total_pending = waiting_unclaimed + under_review

    reviews = db.query(Review).all()
    approved = sum(1 for r in reviews if r.decision == "approve")
    corrected = sum(1 for r in reviews if r.decision == "edit")
    rejected = sum(1 for r in reviews if r.decision == "reject")
    my_reviewed = sum(1 for r in reviews if r.reviewer_id == current_user.id)
    my_claimed = db.query(Case).filter(Case.status == "under_review", Case.claimed_by_id == current_user.id).count()

    return ReviewStatsResponse(
        total_received=total_pending + len(reviews),
        total_pending=total_pending,
        waiting_unclaimed=waiting_unclaimed,
        under_review=under_review,
        total_reviewed=len(reviews),
        approved_cases=approved,
        corrected_cases=corrected,
        rejected_cases=rejected,
        my_reviewed_count=my_reviewed,
        my_claimed_count=my_claimed,
    )


@router.get("/history", response_model=ReviewHistoryResponse)
def get_review_history(
    mine_only: bool = Query(default=False),
    decision: str = Query(default="all"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(require_roles("REVIEWER", "ADMIN")),
    db: Session = Depends(get_db),
):
    """Return reviewer activity history with decision, case details, and audit metadata."""
    q = db.query(Review).options(joinedload(Review.case), joinedload(Review.reviewer))
    if mine_only:
        q = q.filter(Review.reviewer_id == current_user.id)
    dec = (decision or "all").strip().lower()
    if dec in ("approve", "edit", "reject"):
        q = q.filter(Review.decision == dec)
    rows = q.order_by(Review.reviewed_at.desc(), Review.id.desc()).all()

    total = len(rows)
    total_pages = max(1, math.ceil(total / page_size))
    start = (page - 1) * page_size
    page_rows = rows[start : start + page_size]

    items = [
        ReviewHistoryItem(
            review_id=r.id,
            case_id=r.case_id,
            question=r.case.question if r.case else "",
            subject=r.case.subject if r.case else "General",
            decision=r.decision,  # type: ignore[arg-type]
            final_answer=r.case.final_answer if (r.case and r.decision != "reject") else None,
            rejection_reason=r.rejection_reason,
            note=r.note,
            reviewer_id=r.reviewer_id,
            reviewer_name=r.reviewer.name if r.reviewer else f"reviewer-{r.reviewer_id}",
            reviewed_at=r.reviewed_at.isoformat(),
        )
        for r in page_rows
    ]
    return ReviewHistoryResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.post("/{case_id}/claim", response_model=CaseResponse)
def claim_case_for_review(
    case_id: int,
    current_user: User = Depends(require_roles("REVIEWER", "ADMIN")),
    db: Session = Depends(get_db),
):
    """Mark a pending case as 'under_review' claimed by the active reviewer."""
    case = _review_case_query(db).filter(Case.id == case_id).first()
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")
    if case.review is not None or case.status == "resolved":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This case has already been reviewed.")
    if case.status == "under_review" and case.claimed_by_id not in (None, current_user.id):
        if current_user.role.upper() != "ADMIN":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This case is currently under review by another reviewer.",
            )

    now = datetime.now(timezone.utc)
    case.status = "under_review"
    case.claimed_by_id = current_user.id
    case.claimed_at = now
    case.updated_at = now
    db.add(
        ReviewAssignment(
            case_id=case.id,
            reviewer_id=current_user.id,
            assigned_by_id=None,
            assignment_type="claim",
            created_at=now,
        )
    )
    log_audit(db, current_user.id, "review.claim", entity_id=case.id, metadata={"reviewer": current_user.email})
    db.commit()

    updated = _review_case_query(db).filter(Case.id == case.id).first()
    return serialize_case(updated, viewer_role=current_user.role)


@router.post("/{case_id}/release", response_model=CaseResponse)
def release_claimed_case(
    case_id: int,
    current_user: User = Depends(require_roles("REVIEWER", "ADMIN")),
    db: Session = Depends(get_db),
):
    """Return an 'under_review' case back to 'pending' status."""
    case = _review_case_query(db).filter(Case.id == case_id).first()
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")
    if case.status != "under_review":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Case is not currently under review.")
    if case.claimed_by_id not in (None, current_user.id) and current_user.role.upper() != "ADMIN":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the claiming reviewer or an admin can release this case.")

    now = datetime.now(timezone.utc)
    prev_reviewer_id = case.claimed_by_id
    case.status = "pending"
    case.claimed_by_id = None
    case.claimed_at = None
    case.updated_at = now
    db.add(
        ReviewAssignment(
            case_id=case.id,
            reviewer_id=prev_reviewer_id,
            assigned_by_id=current_user.id,
            assignment_type="release",
            created_at=now,
        )
    )
    log_audit(db, current_user.id, "review.release", entity_id=case.id)
    db.commit()

    updated = _review_case_query(db).filter(Case.id == case.id).first()
    return serialize_case(updated, viewer_role=current_user.role)


@router.post("/{case_id}", response_model=CaseResponse)
def submit_review(
    case_id: int,
    payload: ReviewDecisionRequest,
    current_user: User = Depends(require_roles("REVIEWER", "ADMIN")),
    db: Session = Depends(get_db),
):
    """Record an approve, edit (correct), or reject decision for a pending or under-review case."""
    case = _review_case_query(db).filter(Case.id == case_id).first()
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")

    if case.review is not None or case.status == "resolved":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This case has already been reviewed.",
        )
    if case.status == "under_review" and case.claimed_by_id not in (None, current_user.id):
        if current_user.role.upper() != "ADMIN":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This case is currently claimed by another reviewer.",
            )

    note = (payload.note or "").strip()
    edited = (payload.edited_answer or "").strip() if payload.edited_answer else None
    rejection_reason = (payload.rejection_reason or "").strip() if payload.rejection_reason else None

    if payload.decision == "edit":
        if len(note) < 3:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="A reviewer note (at least 3 characters) is required for corrections.",
            )
        if not edited:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Corrected answer text is required when decision is 'edit'.",
            )
        edit_safety = assess_safety(edited)
        if edit_safety.is_emergency and "emergency" not in edited.lower() and "seek immediate" not in edited.lower():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Reviewer response mentions an emergency condition without advising immediate emergency care.",
            )

    if payload.decision == "reject":
        effective_reason = rejection_reason or note
        if len(effective_reason) < 3:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="A mandatory rejection reason (at least 3 characters) is required when rejecting an answer.",
            )
        rejection_reason = effective_reason
        if not note:
            note = effective_reason

    t1 = next((p for p in case.predictions if p.tier == 1), None)
    t2 = next((p for p in case.predictions if p.tier == 2), None)

    if payload.decision == "approve":
        candidate = t2.predicted_answer if t2 else (t1.predicted_answer if t1 else None)
        if not candidate:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No draft available to approve.")
        final_answer = candidate
    elif payload.decision == "edit":
        final_answer = edited
    else:  # reject
        final_answer = None

    now = datetime.now(timezone.utc)
    review = Review(
        case_id=case.id,
        reviewer_id=current_user.id,
        decision=payload.decision,
        edited_answer=edited if payload.decision == "edit" else None,
        rejection_reason=rejection_reason if payload.decision == "reject" else None,
        note=note,
        reviewed_at=now,
    )
    case.status = "resolved"
    case.final_answer = final_answer
    case.updated_at = now
    db.add(review)
    log_audit(
        db,
        current_user.id,
        f"review.{payload.decision}",
        entity_id=case.id,
        metadata={
            "decision": payload.decision,
            "note": note,
            "rejection_reason": rejection_reason,
        },
    )
    db.commit()

    updated = _review_case_query(db).filter(Case.id == case.id).first()
    return serialize_case(updated, viewer_role=current_user.role)
