"""Question answering, case history, personal review tracking, and side-by-side comparison routes."""

from datetime import datetime, timezone
import json
import time
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, joinedload

from backend.app.database import get_db
from backend.app.models.case import Case, ChatMessage, Conversation, ModelPrediction, Review
from backend.app.models.user import User
from backend.app.schemas import (
    AskRequest,
    CaseResponse,
    ChatMessageResponse,
    CompareRequest,
    CompareResponse,
    CompareSystemBaseline,
    ConversationDetailResponse,
    ConversationSummaryResponse,
    EvidenceItem,
    MCQOptions,
    MyReviewsSummaryResponse,
    RequestReviewPayload,
    SignalScores,
)
from backend.app.security import get_current_user, rate_limit_dependency
from backend.app.services.audit_service import log_audit
from backend.app.services.model_service import get_model_bundle, load_routing_thresholds, serialize_case
from ml.safety import DISCLAIMER

router = APIRouter(prefix="/api", tags=["Questions & Cases"])


def _case_query(db: Session):
    return db.query(Case).options(
        joinedload(Case.predictions),
        joinedload(Case.review).joinedload(Review.reviewer),
        joinedload(Case.user),
        joinedload(Case.claimed_by),
        joinedload(Case.assigned_by),
    )


@router.post(
    "/ask",
    response_model=CaseResponse,
    dependencies=[Depends(rate_limit_dependency("ask", max_per_minute=40))],
)
def ask_question(
    payload: AskRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Run real ML inference, confidence scoring, safety checks, and three-tier routing."""
    bundle = get_model_bundle()
    if not bundle.loaded:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=bundle.load_error or "Model artifacts are not loaded. Run training first.",
        )

    now = datetime.now(timezone.utc)
    conv: Conversation | None = None
    if payload.conversation_id is not None:
        conv = db.query(Conversation).filter(Conversation.id == payload.conversation_id).first()
        if conv is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
        if conv.user_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorized to access another user's conversation.",
            )

    thresholds = load_routing_thresholds(db)
    opts_dict = payload.options.model_dump() if payload.options else None
    history_list = (
        [turn.model_dump() for turn in payload.conversation_history]
        if payload.conversation_history
        else None
    )
    if history_list is None and conv is not None:
        prior_cases = (
            db.query(Case)
            .filter(Case.conversation_id == conv.id, Case.user_id == current_user.id)
            .order_by(Case.created_at.asc(), Case.id.asc())
            .all()
        )
        if prior_cases:
            history_list = [
                {
                    "question": pc.question,
                    "answer": pc.final_answer or "",
                    "subject": pc.subject,
                }
                for pc in prior_cases[-5:]
            ]

    result = bundle.predict(
        question=payload.question,
        options=opts_dict,
        subject=payload.subject,
        context=payload.context,
        thresholds=thresholds,
        conversation_history=history_list,
    )

    if conv is None:
        title_clean = payload.question.strip()[:120]
        conv = Conversation(
            user_id=current_user.id,
            title=title_clean,
            subject=payload.subject,
            created_at=now,
            updated_at=now,
        )
        db.add(conv)
        db.flush()
    else:
        conv.updated_at = now

    case = Case(
        user_id=current_user.id,
        conversation_id=conv.id,
        question=payload.question,
        options_json=json.dumps(opts_dict, ensure_ascii=False) if opts_dict else None,
        subject=payload.subject,
        route=result.route,
        confidence_band=result.band,
        risk_flag=bool(result.risk_flag),
        risk_reason=result.risk_reason,
        status=result.status,
        final_answer=result.final_answer,
        routing_reason=result.reason,
        created_at=now,
        updated_at=now,
    )
    db.add(case)
    db.flush()

    db.add(
        ChatMessage(
            conversation_id=conv.id,
            user_id=current_user.id,
            case_id=case.id,
            sender="user",
            content=payload.question,
            created_at=now,
        )
    )
    assistant_content = (
        result.final_answer
        if result.final_answer
        else f"[{result.status.upper()}] {result.reason}"
    )
    db.add(
        ChatMessage(
            conversation_id=conv.id,
            user_id=current_user.id,
            case_id=case.id,
            sender="assistant",
            content=assistant_content,
            created_at=now,
        )
    )

    t1_signals_payload = {
        **result.t1_signals_json,
        "calibrated_prob": result.calibrated_prob,
        "confidence_label": result.confidence_label,
        "emergency_advice": result.emergency_advice,
        "clarification_needed": result.clarification_needed,
        "is_abstained": result.is_abstained,
    }
    db.add(
        ModelPrediction(
            case_id=case.id,
            model_name=bundle.tier1_art.get("model_name", "Tier1-TFIDF-LogisticRegression"),
            model_version=result.model_version,
            tier=1,
            predicted_answer=result.tier1_answer,
            confidence=float(result.score),
            signals_json=json.dumps(t1_signals_payload, ensure_ascii=False),
            evidence_json=json.dumps(result.evidence, ensure_ascii=False),
            latency_ms=float(result.latency_ms if result.tier_used == 1 else round(result.latency_ms * 0.45, 2)),
            created_at=now,
        )
    )

    if result.tier_used == 2 and result.tier2_answer is not None:
        db.add(
            ModelPrediction(
                case_id=case.id,
                model_name=bundle.tier2_art.get("model_name", "Tier2-BM25-HistGradientBoosting"),
                model_version=bundle.tier2_art.get("model_version", "1.0.0"),
                tier=2,
                predicted_answer=result.tier2_answer,
                confidence=float(result.tier2_score or result.score),
                signals_json=json.dumps(result.t2_signals_json or {}, ensure_ascii=False),
                evidence_json=json.dumps(result.evidence, ensure_ascii=False),
                latency_ms=round(result.latency_ms * 0.55, 2),
                created_at=now,
            )
        )

    log_audit(
        db,
        current_user.id,
        "case.ask",
        entity_id=case.id,
        metadata={"route": result.route, "band": result.band, "risk_flag": result.risk_flag},
    )
    db.commit()

    saved = _case_query(db).filter(Case.id == case.id).first()
    return serialize_case(saved, viewer_role=current_user.role)


@router.get("/cases", response_model=list[CaseResponse])
def list_cases(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    List cases visible to the current user.
    USER sees only their own cases; REVIEWER/ADMIN see all cases.
    """
    q = _case_query(db)
    if current_user.role.upper() == "USER":
        q = q.filter(Case.user_id == current_user.id)
    rows = q.order_by(Case.created_at.desc(), Case.id.desc()).all()
    return [serialize_case(c, viewer_role=current_user.role) for c in rows]


@router.get("/history", response_model=list[CaseResponse])
def my_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return the authenticated user's personal question history."""
    rows = (
        _case_query(db)
        .filter(Case.user_id == current_user.id)
        .order_by(Case.created_at.desc(), Case.id.desc())
        .all()
    )
    return [serialize_case(c, viewer_role=current_user.role) for c in rows]


@router.get("/my-reviews", response_model=list[CaseResponse])
def my_reviews(
    status_filter: str = Query(default="all", alias="status"),
    q: str = Query(default="", max_length=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Return the authenticated user's questions escalated for human review.
    Strictly scoped to current_user.id and strips internal reviewer notes/identities.
    """
    rows = (
        _case_query(db)
        .filter(
            Case.user_id == current_user.id,
            (Case.route == "human") | (Case.status.in_(["pending", "under_review", "resolved"])),
        )
        .order_by(Case.created_at.desc(), Case.id.desc())
        .all()
    )

    sf = (status_filter or "all").strip().lower()
    search = q.strip().lower()

    filtered: list[Case] = []
    for c in rows:
        if sf == "pending" and c.status != "pending":
            continue
        elif sf == "under_review" and c.status != "under_review":
            continue
        elif sf == "approved" and not (c.status == "resolved" and c.review and c.review.decision == "approve"):
            continue
        elif sf == "corrected" and not (c.status == "resolved" and c.review and c.review.decision == "edit"):
            continue
        elif sf == "rejected" and not (c.status == "resolved" and c.review and c.review.decision == "reject"):
            continue

        if search and search not in c.question.lower() and search not in c.subject.lower() and str(c.id) != search:
            continue
        filtered.append(c)

    # Always use USER view masking on personal review tracking so internal notes never leak
    return [serialize_case(c, viewer_role="USER") for c in filtered]


@router.get("/my-reviews/summary", response_model=MyReviewsSummaryResponse)
def my_reviews_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Summary counts of the current user's escalated review cases."""
    rows = (
        _case_query(db)
        .filter(
            Case.user_id == current_user.id,
            (Case.route == "human") | (Case.status.in_(["pending", "under_review", "resolved"])),
        )
        .all()
    )
    pending = sum(1 for c in rows if c.status == "pending")
    under_review = sum(1 for c in rows if c.status == "under_review")
    approved = sum(1 for c in rows if c.status == "resolved" and c.review and c.review.decision == "approve")
    corrected = sum(1 for c in rows if c.status == "resolved" and c.review and c.review.decision == "edit")
    rejected = sum(1 for c in rows if c.status == "resolved" and c.review and c.review.decision == "reject")
    return MyReviewsSummaryResponse(
        total_submitted_for_review=len(rows),
        pending=pending,
        under_review=under_review,
        approved=approved,
        corrected=corrected,
        rejected=rejected,
    )


@router.get("/cases/{case_id}", response_model=CaseResponse)
def get_case(
    case_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Fetch a single case, enforcing cross-user privacy for standard USER accounts."""
    case = _case_query(db).filter(Case.id == case_id).first()
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")
    if current_user.role.upper() == "USER" and case.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to access another user's case.",
        )
    return serialize_case(case, viewer_role=current_user.role)


@router.post("/cases/{case_id}/request-review", response_model=CaseResponse)
def request_human_review(
    case_id: int,
    payload: RequestReviewPayload | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Allow a user to submit an answered query to the human reviewer queue."""
    case = _case_query(db).filter(Case.id == case_id).first()
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found.")
    if case.user_id != current_user.id and current_user.role.upper() != "ADMIN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to submit another user's query for review.",
        )
    if case.status in ("pending", "under_review"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This query is already in the human review queue.",
        )
    if case.status == "resolved" or case.review is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This query has already been reviewed.",
        )

    now = datetime.now(timezone.utc)
    user_reason = (payload.reason or "").strip() if payload else ""
    case.route = "human"
    case.status = "pending"
    case.final_answer = None
    case.routing_reason = (
        f"User requested human verification: {user_reason}"
        if user_reason
        else "Submitted by user for human clinical review."
    )
    case.updated_at = now
    log_audit(
        db,
        current_user.id,
        "case.request_review",
        entity_id=case.id,
        metadata={"reason": user_reason or "user_requested"},
    )
    db.commit()

    updated = _case_query(db).filter(Case.id == case.id).first()
    return serialize_case(updated, viewer_role=current_user.role)


@router.get("/conversations", response_model=list[ConversationSummaryResponse])
def list_conversations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return the authenticated user's persisted chat conversations."""
    convs = (
        db.query(Conversation)
        .filter(Conversation.user_id == current_user.id)
        .order_by(Conversation.updated_at.desc(), Conversation.id.desc())
        .all()
    )
    out: list[ConversationSummaryResponse] = []
    for conv in convs:
        msg_count = db.query(ChatMessage).filter(ChatMessage.conversation_id == conv.id).count()
        case_count = db.query(Case).filter(Case.conversation_id == conv.id).count()
        out.append(
            ConversationSummaryResponse(
                id=conv.id,
                title=conv.title,
                subject=conv.subject,
                message_count=msg_count,
                case_count=case_count,
                created_at=conv.created_at.isoformat(),
                updated_at=conv.updated_at.isoformat(),
            )
        )
    return out


@router.get("/conversations/{conversation_id}", response_model=ConversationDetailResponse)
def get_conversation_detail(
    conversation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Fetch a single persisted conversation and its cases/messages with user isolation."""
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if conv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    if conv.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to access another user's conversation.",
        )

    messages = (
        db.query(ChatMessage)
        .filter(ChatMessage.conversation_id == conv.id)
        .order_by(ChatMessage.created_at.asc(), ChatMessage.id.asc())
        .all()
    )
    cases = (
        _case_query(db)
        .filter(Case.conversation_id == conv.id)
        .order_by(Case.created_at.asc(), Case.id.asc())
        .all()
    )
    return ConversationDetailResponse(
        id=conv.id,
        title=conv.title,
        subject=conv.subject,
        created_at=conv.created_at.isoformat(),
        updated_at=conv.updated_at.isoformat(),
        messages=[
            ChatMessageResponse(
                id=m.id,
                conversation_id=m.conversation_id,
                case_id=m.case_id,
                sender=m.sender,  # type: ignore[arg-type]
                content=m.content,
                created_at=m.created_at.isoformat(),
            )
            for m in messages
        ],
        cases=[serialize_case(c, viewer_role=current_user.role) for c in cases],
    )


@router.post(
    "/compare",
    response_model=CompareResponse,
    dependencies=[Depends(rate_limit_dependency("compare", max_per_minute=30))],
)
def compare_systems(
    payload: CompareRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Fairly compare System A (ungated Tier 1 baseline) vs System B (ConfiRoute)
    using the exact same question, options, and initial Tier 1 prediction.
    High-risk baseline drafts are restricted from ordinary users.
    """
    bundle = get_model_bundle()
    if not bundle.loaded:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=bundle.load_error or "Model artifacts are not loaded.",
        )

    thresholds = load_routing_thresholds(db)
    opts_dict = payload.options.model_dump() if payload.options else None

    t0 = time.perf_counter()
    res = bundle.predict(
        question=payload.question,
        options=opts_dict,
        subject=payload.subject,
        thresholds=thresholds,
    )
    total_ms = round((time.perf_counter() - t0) * 1000, 2)

    is_privileged = current_user.role.upper() in ("REVIEWER", "ADMIN")
    restricted = (not is_privileged) and res.risk_flag

    baseline = CompareSystemBaseline(
        system_name="Tier 1 Baseline (No Confidence Routing)",
        answer=None if restricted else res.tier1_answer,
        restricted_for_safety=restricted,
        confidence_displayed="Not evaluated (always releases draft)",
        latency_ms=round(res.latency_ms * 0.45, 2) if res.tier_used == 2 else res.latency_ms,
        calls=1,
        notes=(
            "Draft hidden for ordinary users because the medical safety layer flagged this query as high risk."
            if restricted
            else "Releases the initial Tier 1 prediction directly without confidence gating, verification, or safety hold."
        ),
    )

    now_iso = datetime.now(timezone.utc).isoformat()
    confiroute_case = CaseResponse(
        id=0,
        user_id=current_user.id,
        ts=now_iso,
        updated_at=now_iso,
        question=payload.question,
        options=MCQOptions(**opts_dict) if opts_dict else None,
        subject=payload.subject,
        tier1_answer=None if restricted else res.tier1_answer,
        signals=SignalScores(s1=res.s1, s2=res.s2, s3=res.s3),
        score=res.score,
        calibrated_prob=res.calibrated_prob,
        confidence_label=res.confidence_label,
        risk_flag=res.risk_flag,
        risk_reason=res.risk_reason,
        emergency_advice=res.emergency_advice,
        clarification_needed=res.clarification_needed,
        is_abstained=res.is_abstained,
        route=res.route,  # type: ignore[arg-type]
        band=res.band,  # type: ignore[arg-type]
        status=res.status,  # type: ignore[arg-type]
        tier_used=2 if res.tier_used == 2 else 1,
        tier2_answer=None if restricted else res.tier2_answer,
        tier2_score=res.tier2_score,
        final_answer=res.final_answer,
        reason=res.reason,
        calls=res.calls,
        cost_equiv=None,
        latency_ms=total_ms,
        evidence=[EvidenceItem(**e) for e in res.evidence],
        model_version=res.model_version,
        review=None,
        disclaimer=DISCLAIMER,
    )

    if res.band == "red":
        banner = "System A would release its initial prediction immediately. ConfiRoute held the answer for human review."
    elif res.band == "yellow":
        banner = "ConfiRoute routed this medium-confidence question through Tier 2 BM25/Gradient-Boosting verification."
    else:
        banner = "Both systems produced an answer; ConfiRoute verified confidence signals (>= 0.80) and attached retrieved evidence."

    log_audit(db, current_user.id, "case.compare", metadata={"route": res.route, "band": res.band})
    db.commit()

    return CompareResponse(baseline=baseline, confiroute=confiroute_case, summary_banner=banner)
