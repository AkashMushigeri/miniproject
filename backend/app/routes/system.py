"""System health, readiness, model info/metrics, settings, and admin user role routes."""

from datetime import datetime, timezone
import json
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.app.config import get_settings
from backend.app.database import get_db
from backend.app.models.audit import Setting
from backend.app.models.user import User
from backend.app.schemas import RoleUpdateRequest, SettingsUpdateRequest, UserResponse
from backend.app.services.audit_service import log_audit
from backend.app.services.model_service import get_model_bundle
from backend.app.security import get_current_user, require_roles

router = APIRouter(prefix="/api", tags=["System & Settings"])


@router.get("/health")
def health():
    """Liveness probe."""
    return {"status": "ok", "service": "ConfiRoute API"}


@router.get("/ready")
def ready(db: Session = Depends(get_db)):
    """Readiness probe verifying SQLite connection and trained ML artifacts."""
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Database unavailable: {exc}",
        ) from exc

    bundle = get_model_bundle()
    if not bundle.loaded:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=bundle.load_error or "Trained ML artifacts not found.",
        )

    return {
        "status": "ready",
        "database": "connected",
        "kb_documents": len(bundle.docs),
        "tier1_model": bundle.tier1_art.get("model_name"),
        "tier2_model": bundle.tier2_art.get("model_name"),
        "calibrated": bundle.cal_art is not None,
        "semantic_index": bundle.semantic_art is not None,
        "nlp_models": bundle.nlp_models is not None,
    }


@router.get("/model/info")
def model_info(current_user: User = Depends(get_current_user)):
    """Return metadata about the trained ML artifacts and dataset statistics."""
    bundle = get_model_bundle()
    settings = get_settings()
    stats_path = Path(settings.REPORTS_DIR) / "dataset_statistics.json"
    dataset_stats = json.loads(stats_path.read_text(encoding="utf-8")) if stats_path.exists() else {}

    return {
        "loaded": bundle.loaded,
        "load_error": bundle.load_error,
        "kb_documents": len(bundle.docs) if bundle.loaded else 0,
        "tier1": {
            "model_name": bundle.tier1_art.get("model_name"),
            "model_version": bundle.tier1_art.get("model_version"),
            "trained_at": bundle.tier1_art.get("trained_at"),
            "train_questions": bundle.tier1_art.get("train_questions"),
            "val_mcq_accuracy": bundle.tier1_art.get("val_mcq_accuracy"),
        }
        if bundle.loaded
        else None,
        "tier2": {
            "model_name": bundle.tier2_art.get("model_name"),
            "model_version": bundle.tier2_art.get("model_version"),
            "trained_at": bundle.tier2_art.get("trained_at"),
            "train_questions": bundle.tier2_art.get("train_questions"),
            "val_mcq_accuracy": bundle.tier2_art.get("val_mcq_accuracy"),
        }
        if bundle.loaded
        else None,
        "pubmedqa": {
            "model_name": bundle.pubmedqa_art.get("model_name"),
            "test_accuracy": bundle.pubmedqa_art.get("test_accuracy"),
            "test_macro_f1": bundle.pubmedqa_art.get("test_macro_f1"),
        }
        if bundle.pubmedqa_art
        else None,
        "external_ai_enabled": settings.ENABLE_EXTERNAL_AI and bool(settings.GEMINI_API_KEY),
        "dataset_statistics": dataset_stats,
    }


@router.get("/model/metrics")
def model_metrics(current_user: User = Depends(get_current_user)):
    """Return real offline held-out evaluation metrics from reports/metrics.json."""
    settings = get_settings()
    metrics_path = Path(settings.REPORTS_DIR) / "metrics.json"
    if not metrics_path.exists():
        return {"available": False, "detail": "Evaluation has not been run yet. Run `python -m ml.evaluate`."}
    data = json.loads(metrics_path.read_text(encoding="utf-8"))
    return {"available": True, **data}


@router.get("/settings")
def get_app_settings(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return synchronized routing thresholds and dashboard alert limits."""
    rows = db.query(Setting).all()
    kv = {r.setting_key: r.setting_value for r in rows}
    return {
        "high_confidence_threshold": float(kv.get("high_confidence_threshold", 0.80)),
        "low_confidence_threshold": float(kv.get("low_confidence_threshold", 0.50)),
        "tier2_accept_threshold": float(kv.get("tier2_accept_threshold", 0.80)),
        "alert_esc_pct": int(kv.get("alert_esc_pct", 40)),
        "alert_backlog": int(kv.get("alert_backlog", 5)),
        "alert_repeat_low": int(kv.get("alert_repeat_low", 3)),
    }


@router.patch("/settings")
def update_app_settings(
    payload: SettingsUpdateRequest,
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    """Allow ADMIN users to update routing thresholds and alert limits persistently."""
    updates = payload.model_dump(exclude_none=True)
    # Ensure low < high invariant
    rows = {r.setting_key: r for r in db.query(Setting).all()}
    high = float(updates.get("high_confidence_threshold", rows["high_confidence_threshold"].setting_value))
    low = float(updates.get("low_confidence_threshold", rows["low_confidence_threshold"].setting_value))
    if low >= high:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="low_confidence_threshold must be strictly less than high_confidence_threshold.",
        )

    now = datetime.now(timezone.utc)
    for k, v in updates.items():
        if k in rows:
            rows[k].setting_value = str(v)
            rows[k].updated_at = now
        else:
            db.add(Setting(setting_key=k, setting_value=str(v), updated_at=now))

    log_audit(db, current_user.id, "settings.update", metadata=updates)
    db.commit()
    return get_app_settings(current_user=current_user, db=db)


@router.get("/admin/users", response_model=list[UserResponse])
def list_users(
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    """List users for ADMIN role management."""
    users = db.query(User).order_by(User.id.asc()).all()
    return [
        UserResponse(
            id=u.id,
            name=u.name,
            email=u.email,
            role=u.role,
            is_active=bool(u.is_active),
            created_at=u.created_at.isoformat(),
        )
        for u in users
    ]


@router.patch("/admin/users/{user_id}/role", response_model=UserResponse)
def update_user_role(
    user_id: int,
    payload: RoleUpdateRequest,
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
):
    """Allow ADMIN to update a user's role."""
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    user.role = payload.role
    log_audit(db, current_user.id, "admin.update_role", entity_id=user.id, metadata={"role": payload.role})
    db.commit()
    db.refresh(user)
    return UserResponse(
        id=user.id,
        name=user.name,
        email=user.email,
        role=user.role,
        is_active=bool(user.is_active),
        created_at=user.created_at.isoformat(),
    )
