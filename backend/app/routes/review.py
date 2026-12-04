"""Human-in-the-loop review queue and decision routes."""

from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, joinedload

from backend.app.database import get_db
from backend.app.models.case import Case, Review
from backend.app.models.user import User
from backend.app.schemas import CaseResponse, ReviewDecisionRequest
from backend.app.security import require_roles
from backend.app.services.audit_service import log_audit
from backend.app.services.model_service import serialize_case
from ml.safety import assess_safety

router = APIRouter(prefix="/api/review", tags=["Human Review"])


@router.get("/queue", response_model=list[CaseResponse])
def get_review_queue(
    current_user: User = Depends(require_roles("REVIEWER", "ADMIN")),
    db: Session = Depends(get_db),
):
    """Return pending and resolved cases for authorized reviewers and admins."""
    rows = (
        db.query(Case)
        .options(joinedload(Case.predictions), joinedload(Case.review))
        .filter((Case.status == "pending") | (Case.route == "human"))
        .order_by(Case.created_at.desc(), Case.id.desc())
        .all()
    )
    return [serialize_case(c, viewer_role=current_user.role) for c in rows]


@router.post("/{case_id}", response_model=CaseResponse)
def submit_review(
    case_id: int,
    payload: ReviewDecisionRequest,
    current_user: User = Depends(require_roles("REVIEWER", "ADMIN")),
    db: Session = Depends(get_db),
):
    """Record an approve, edit, or reject decision for a pending case."""
    case = (
        db.query(Case)
        .options(joinedload(Case.predictions), joinedload(Case.review))
        .filter(Case.id == case_id)
        .first()
    )
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")

    if case.review is not None or case.status == "resolved":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This case has already been reviewed.",
        )

    note = (payload.note or "").strip()
    edited = (payload.edited_answer or "").strip() if payload.edited_answer else None

    if payload.decision in ("edit", "reject") and len(note) < 3:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="A reviewer note (at least 3 characters) is required for edits and rejections.",
        )

    if payload.decision == "edit":
        if not edited:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Edited answer text is required when decision is 'edit'.",
            )
        # Apply safety check on reviewer-edited answers intended for ordinary users
        edit_safety = assess_safety(edited)
        if edit_safety.is_emergency and "emergency" not in edited.lower() and "seek immediate" not in edited.lower():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Reviewer response mentions an emergency condition without advising immediate emergency care.",
            )

    t1 = next((p for p in case.predictions if p.tier == 1), None)
    t2 = next((p for p in case.predictions if p.tier == 2), None)

    if payload.decision == "approve":
        # Prevent approving an abstained placeholder or empty draft blindly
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
        metadata={"note": note},
    )
    db.commit()

    updated = (
        db.query(Case)
        .options(joinedload(Case.predictions), joinedload(Case.review))
        .filter(Case.id == case.id)
        .first()
    )
    return serialize_case(updated, viewer_role=current_user.role)
