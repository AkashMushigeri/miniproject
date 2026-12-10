"""Singleton ML model service, threshold loader, and CaseResponse serializer."""

from __future__ import annotations

import json
import threading
from sqlalchemy.orm import Session

from backend.app.config import get_settings
from backend.app.models.audit import Setting
from backend.app.models.case import Case
from backend.app.schemas import CaseResponse, EvidenceItem, MCQOptions, ReviewSummary, SignalScores
from backend.app.services.artifact_service import ensure_artifacts
from ml.inference import ConfiRouteModelBundle
from ml.routing import RoutingThresholds

_lock = threading.Lock()
_bundle: ConfiRouteModelBundle | None = None


def get_model_bundle(force_reload: bool = False) -> ConfiRouteModelBundle:
    """Return the loaded ML model bundle singleton."""
    global _bundle
    with _lock:
        if _bundle is None or force_reload:
            settings = get_settings()
            if settings.ARTIFACTS_BASE_URL.strip():
                ensure_artifacts(
                    artifacts_dir=settings.ARTIFACTS_DIR,
                    base_url=settings.ARTIFACTS_BASE_URL,
                    auth_token=settings.ARTIFACTS_AUTH_TOKEN,
                )
            b = ConfiRouteModelBundle(settings.ARTIFACTS_DIR)
            b.load()
            _bundle = b
        return _bundle


def load_routing_thresholds(db: Session) -> RoutingThresholds:
    """Read configurable routing thresholds from the persistent settings table."""
    settings = get_settings()
    rows = db.query(Setting).all()
    kv = {r.setting_key: r.setting_value for r in rows}

    def _f(key: str, default: float) -> float:
        try:
            return float(kv.get(key, default))
        except (TypeError, ValueError):
            return default

    return RoutingThresholds(
        high_confidence=_f("high_confidence_threshold", settings.HIGH_CONFIDENCE_THRESHOLD),
        low_confidence=_f("low_confidence_threshold", settings.LOW_CONFIDENCE_THRESHOLD),
        tier2_accept=_f("tier2_accept_threshold", settings.TIER2_ACCEPT_THRESHOLD),
    )


def serialize_case(c: Case, viewer_role: str = "USER") -> CaseResponse:
    """
    Convert ORM Case + ModelPredictions + Review into CaseResponse.
    Enforces strict draft protection and hides internal reviewer metadata/notes from ordinary USER accounts.
    """
    opts = None
    if c.options_json:
        try:
            opts_dict = json.loads(c.options_json)
            opts = MCQOptions(**opts_dict)
        except Exception:
            opts = None

    t1 = next((p for p in c.predictions if p.tier == 1), None)
    t2 = next((p for p in c.predictions if p.tier == 2), None)

    t1_sig = {"s1": 0.0, "s2": 0.0, "s3": 0.0}
    calibrated_prob = None
    confidence_label = "composite"
    evidence_list: list[EvidenceItem] = []

    if t1:
        try:
            sig_data = json.loads(t1.signals_json)
            t1_sig = {
                "s1": float(sig_data.get("s1", 0.0)),
                "s2": float(sig_data.get("s2", 0.0)),
                "s3": float(sig_data.get("s3", 0.0)),
            }
            calibrated_prob = sig_data.get("calibrated_prob")
            confidence_label = sig_data.get("confidence_label", "composite")
        except Exception:
            pass
        try:
            ev_raw = json.loads(t1.evidence_json)
            evidence_list = [EvidenceItem(**e) for e in ev_raw]
        except Exception:
            evidence_list = []

    if t2:
        try:
            ev2_raw = json.loads(t2.evidence_json)
            if ev2_raw:
                evidence_list = [EvidenceItem(**e) for e in ev2_raw]
        except Exception:
            pass

    is_privileged = viewer_role.upper() in ("REVIEWER", "ADMIN")

    review_summary = None
    if c.review:
        if is_privileged:
            reviewer_label = c.review.reviewer.name if c.review.reviewer else f"reviewer-{c.review.reviewer_id}"
            review_summary = ReviewSummary(
                decision=c.review.decision,  # type: ignore[arg-type]
                edited_answer=c.review.edited_answer,
                rejection_reason=c.review.rejection_reason,
                note=c.review.note,
                reviewer=reviewer_label,
                ts=c.review.reviewed_at.isoformat(),
            )
        else:
            # Never expose reviewer identity, internal notes, or raw edited_answer metadata to USER
            review_summary = ReviewSummary(
                decision=c.review.decision,  # type: ignore[arg-type]
                edited_answer=None,
                rejection_reason=c.review.rejection_reason if c.review.decision == "reject" else None,
                note="",
                reviewer="ConfiRoute Clinical Review",
                ts=c.review.reviewed_at.isoformat(),
            )

    is_rejected = c.review is not None and c.review.decision == "reject"
    is_waiting_review = c.status in ("pending", "under_review")
    hide_draft = (not is_privileged) and ((is_waiting_review and c.risk_flag) or is_rejected)

    tier1_ans = None if hide_draft else (t1.predicted_answer if t1 else "")
    tier2_ans = None if hide_draft else (t2.predicted_answer if t2 else None)

    t1_conf = float(t1.confidence) if t1 else 0.0
    t2_conf = float(t2.confidence) if t2 else None
    total_latency = round(sum(float(p.latency_ms) for p in c.predictions), 2)

    emergency_advice = None
    clarification_needed = False
    is_abstained = False
    if t1:
        try:
            sig_data = json.loads(t1.signals_json)
            emergency_advice = sig_data.get("emergency_advice")
            clarification_needed = bool(sig_data.get("clarification_needed", False))
            is_abstained = bool(sig_data.get("is_abstained", False))
        except Exception:
            pass

    claimed_by_label = None
    assigned_by_label = None
    submitted_name = None
    submitted_email = None
    if is_privileged:
        if c.claimed_by is not None:
            claimed_by_label = c.claimed_by.name
        elif c.claimed_by_id is not None:
            claimed_by_label = f"reviewer-{c.claimed_by_id}"
        if getattr(c, "assigned_by", None) is not None:
            assigned_by_label = c.assigned_by.name
        elif getattr(c, "assigned_by_id", None) is not None:
            assigned_by_label = f"admin-{c.assigned_by_id}"
        if c.user is not None:
            submitted_name = c.user.name
            submitted_email = c.user.email

    hide_final = is_rejected or (not is_privileged and is_waiting_review)

    return CaseResponse(
        id=c.id,
        user_id=c.user_id,
        conversation_id=getattr(c, "conversation_id", None),
        ts=c.created_at.isoformat(),
        updated_at=c.updated_at.isoformat() if c.updated_at else c.created_at.isoformat(),
        question=c.question,
        options=opts,
        subject=c.subject,
        tier1_answer=tier1_ans,
        signals=SignalScores(**t1_sig),
        score=round(t1_conf, 4),
        calibrated_prob=calibrated_prob,
        confidence_label=confidence_label,
        risk_flag=bool(c.risk_flag),
        risk_reason=c.risk_reason,
        emergency_advice=emergency_advice,
        clarification_needed=clarification_needed,
        is_abstained=is_abstained,
        route=c.route,  # type: ignore[arg-type]
        band=c.confidence_band,  # type: ignore[arg-type]
        status=c.status,  # type: ignore[arg-type]
        tier_used=2 if t2 is not None else 1,
        tier2_answer=tier2_ans,
        tier2_score=round(t2_conf, 4) if t2_conf is not None else None,
        final_answer=None if hide_final else c.final_answer,
        reason=c.routing_reason,
        calls=2 if t2 is not None else 1,
        cost_equiv=None,
        latency_ms=total_latency,
        evidence=evidence_list,
        model_version=t1.model_version if t1 else None,
        claimed_by=claimed_by_label,
        claimed_at=c.claimed_at.isoformat() if (is_privileged and c.claimed_at) else None,
        assigned_by=assigned_by_label,
        assigned_at=c.assigned_at.isoformat() if (is_privileged and getattr(c, "assigned_at", None)) else None,
        submitted_by_name=submitted_name,
        submitted_by_email=submitted_email,
        review=review_summary,
    )
