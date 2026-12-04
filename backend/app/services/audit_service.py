"""Audit log persistence helper."""

from datetime import datetime, timezone
import json
from typing import Any
from sqlalchemy.orm import Session

from backend.app.models.audit import AuditLog


def log_audit(
    db: Session,
    user_id: int | None,
    action: str,
    entity_id: str | int | None = None,
    metadata: dict[str, Any] | None = None,
) -> None:
    """Append an audit trail record inside the caller's DB session."""
    entry = AuditLog(
        user_id=user_id,
        action=action,
        entity_id=str(entity_id) if entity_id is not None else None,
        timestamp=datetime.now(timezone.utc),
        metadata_json=json.dumps(metadata, ensure_ascii=False) if metadata else None,
    )
    db.add(entry)
