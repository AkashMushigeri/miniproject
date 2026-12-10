"""Dashboard summary, analytics, and formula-injection-safe CSV export routes."""

import csv
import io
from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session, joinedload

from backend.app.database import get_db
from backend.app.models.case import Case, Review
from backend.app.models.user import User
from backend.app.security import get_current_user
from backend.app.services.audit_service import log_audit
from backend.app.services.model_service import serialize_case

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


def _sanitize_csv_cell(val: object) -> str:
    """Prevent CSV / Excel formula injection by prefixing risky leading characters."""
    if val is None:
        return ""
    s = str(val)
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{s}"
    return s


def _visible_cases(db: Session, user: User) -> list[Case]:
    q = db.query(Case).options(
        joinedload(Case.predictions),
        joinedload(Case.review).joinedload(Review.reviewer),
        joinedload(Case.user),
        joinedload(Case.claimed_by),
    )
    if user.role.upper() == "USER":
        q = q.filter(Case.user_id == user.id)
    return q.order_by(Case.created_at.desc(), Case.id.desc()).all()


@router.get("/summary")
def dashboard_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Aggregate live metrics from persistent database cases."""
    cases = _visible_cases(db, current_user)
    serialized = [serialize_case(c, viewer_role=current_user.role) for c in cases]
    total = len(serialized)
    direct = sum(1 for c in serialized if c.route == "direct")
    tier2 = sum(1 for c in serialized if c.route == "tier2")
    human = sum(1 for c in serialized if c.route == "human")
    pending = sum(1 for c in serialized if c.status in ("pending", "under_review"))
    resolved = sum(1 for c in serialized if c.status == "resolved")
    avg_conf = round(sum(c.score for c in serialized) / total, 4) if total else 0.0
    avg_latency = round(sum(c.latency_ms for c in serialized) / total, 2) if total else 0.0
    avg_calls = round(sum(c.calls for c in serialized) / total, 2) if total else 0.0

    return {
        "scope": "personal" if current_user.role.upper() == "USER" else "global",
        "total_questions": total,
        "direct_answers": direct,
        "tier2_verifications": tier2,
        "human_escalations": human,
        "pending_reviews": pending,
        "completed_reviews": resolved,
        "average_confidence": avg_conf,
        "average_latency_ms": avg_latency,
        "average_model_calls": avg_calls,
    }


@router.get("/analytics")
def dashboard_analytics(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Detailed live analytics: subject breakdown, confidence bins, reviewer decisions, and trend."""
    cases = _visible_cases(db, current_user)
    serialized = [serialize_case(c, viewer_role=current_user.role) for c in cases]

    bins = [{"bin": f"{i/10:.1f}-{(i+1)/10:.1f}", "count": 0} for i in range(10)]
    by_subject: dict[str, dict] = {}
    decisions = {"approve": 0, "edit": 0, "reject": 0}

    for c in serialized:
        idx = min(9, max(0, int(c.score * 10)))
        bins[idx]["count"] += 1

        subj = by_subject.setdefault(
            c.subject,
            {"subject": c.subject, "total": 0, "direct": 0, "tier2": 0, "human": 0, "avg_score": 0.0},
        )
        subj["total"] += 1
        subj[c.route] += 1
        subj["avg_score"] += c.score

        if c.review:
            decisions[c.review.decision] = decisions.get(c.review.decision, 0) + 1

    for s in by_subject.values():
        s["avg_score"] = round(s["avg_score"] / s["total"], 4) if s["total"] else 0.0

    chronological = list(reversed(serialized))
    trend = []
    for i, c in enumerate(chronological):
        window = chronological[max(0, i - 9) : i + 1]
        esc_pct = round(100.0 * sum(1 for x in window if x.route == "human") / len(window), 1)
        trend.append({"n": i + 1, "case_id": c.id, "escalation_pct": esc_pct, "score": c.score})

    return {
        "scope": "personal" if current_user.role.upper() == "USER" else "global",
        "confidence_histogram": bins,
        "subject_performance": list(by_subject.values()),
        "reviewer_decisions": decisions,
        "escalation_trend": trend[-40:],
    }


@router.get("/export")
def export_csv(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Export authorized cases to CSV with spreadsheet formula-injection protection."""
    cases = _visible_cases(db, current_user)
    serialized = [serialize_case(c, viewer_role=current_user.role) for c in cases]

    buf = io.StringIO()
    fieldnames = [
        "id",
        "ts",
        "subject",
        "question",
        "s1",
        "s2",
        "s3",
        "score",
        "calibrated_prob",
        "risk_flag",
        "route",
        "band",
        "status",
        "tier_used",
        "tier1_answer",
        "tier2_answer",
        "tier2_score",
        "final_answer",
        "reason",
        "calls",
        "latency_ms",
        "reviewer",
        "decision",
        "note",
    ]
    writer = csv.DictWriter(buf, fieldnames=fieldnames)
    writer.writeheader()
    for c in serialized:
        writer.writerow(
            {
                "id": c.id,
                "ts": _sanitize_csv_cell(c.ts),
                "subject": _sanitize_csv_cell(c.subject),
                "question": _sanitize_csv_cell(c.question),
                "s1": c.signals.s1,
                "s2": c.signals.s2,
                "s3": c.signals.s3,
                "score": c.score,
                "calibrated_prob": c.calibrated_prob if c.calibrated_prob is not None else "",
                "risk_flag": c.risk_flag,
                "route": c.route,
                "band": c.band,
                "status": c.status,
                "tier_used": c.tier_used,
                "tier1_answer": _sanitize_csv_cell(c.tier1_answer),
                "tier2_answer": _sanitize_csv_cell(c.tier2_answer),
                "tier2_score": c.tier2_score if c.tier2_score is not None else "",
                "final_answer": _sanitize_csv_cell(c.final_answer),
                "reason": _sanitize_csv_cell(c.reason),
                "calls": c.calls,
                "latency_ms": c.latency_ms,
                "reviewer": _sanitize_csv_cell(c.review.reviewer if c.review else ""),
                "decision": _sanitize_csv_cell(c.review.decision if c.review else ""),
                "note": _sanitize_csv_cell(c.review.note if c.review else ""),
            }
        )

    log_audit(db, current_user.id, "dashboard.export_csv", metadata={"row_count": len(serialized)})
    db.commit()

    return Response(
        content=buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="confiroute_results.csv"'},
    )
