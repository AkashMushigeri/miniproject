"""AuditLog, Setting, and ModelRun ORM models."""

from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text

from backend.app.database import Base


class AuditLog(Base):
    """Audit trail for authentication, inference, reviews, and settings changes."""

    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    action = Column(String(120), nullable=False, index=True)
    entity_id = Column(String(64), nullable=True)
    timestamp = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), index=True)
    metadata_json = Column(Text, nullable=True)


class Setting(Base):
    """Persistent configuration key-value store."""

    __tablename__ = "settings"

    id = Column(Integer, primary_key=True, index=True)
    setting_key = Column(String(120), unique=True, nullable=False, index=True)
    setting_value = Column(Text, nullable=False)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class ModelRun(Base):
    """Recorded ML model training and evaluation runs."""

    __tablename__ = "model_runs"

    id = Column(Integer, primary_key=True, index=True)
    model_version = Column(String(64), nullable=False, index=True)
    dataset_version = Column(String(64), nullable=False)
    metrics_json = Column(Text, nullable=False)
    training_date = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    artifact_path = Column(String(255), nullable=False)
