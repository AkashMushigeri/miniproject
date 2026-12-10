"""Case, Conversation, ChatMessage, ModelPrediction, Review, and ReviewAssignment ORM models."""

from datetime import datetime, timezone
from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from backend.app.database import Base


class Conversation(Base):
    """Persistent user chat conversation thread grouping related medical QA turns."""

    __tablename__ = "conversations"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(200), nullable=False)
    subject = Column(String(64), nullable=False, default="General")
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), index=True)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))

    user = relationship("User", foreign_keys=[user_id])
    cases = relationship("Case", back_populates="conversation", order_by="Case.created_at")
    messages = relationship(
        "ChatMessage",
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="ChatMessage.created_at, ChatMessage.id",
    )


class ChatMessage(Base):
    """Individual message inside a persisted user Conversation."""

    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, index=True)
    conversation_id = Column(Integer, ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    case_id = Column(Integer, ForeignKey("cases.id", ondelete="SET NULL"), nullable=True, index=True)
    sender = Column(String(24), nullable=False)  # user | assistant | system
    content = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), index=True)

    conversation = relationship("Conversation", back_populates="messages")


class Case(Base):
    """Medical educational QA case with confidence routing and review state."""

    __tablename__ = "cases"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    conversation_id = Column(Integer, ForeignKey("conversations.id", ondelete="SET NULL"), nullable=True, index=True)
    question = Column(Text, nullable=False)
    options_json = Column(Text, nullable=True)
    subject = Column(String(64), nullable=False, default="General", index=True)
    route = Column(String(32), nullable=False, index=True)  # direct | tier2 | human
    confidence_band = Column(String(16), nullable=False, index=True)  # green | yellow | red
    risk_flag = Column(Boolean, nullable=False, default=False)
    risk_reason = Column(String(255), nullable=True)
    status = Column(String(32), nullable=False, default="answered", index=True)  # answered | pending | under_review | resolved
    final_answer = Column(Text, nullable=True)
    routing_reason = Column(Text, nullable=False)
    claimed_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    claimed_at = Column(DateTime(timezone=True), nullable=True)
    assigned_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    assigned_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), index=True)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))

    user = relationship("User", back_populates="cases", foreign_keys=[user_id])
    conversation = relationship("Conversation", back_populates="cases", foreign_keys=[conversation_id])
    claimed_by = relationship("User", foreign_keys=[claimed_by_id])
    assigned_by = relationship("User", foreign_keys=[assigned_by_id])
    predictions = relationship("ModelPrediction", back_populates="case", cascade="all, delete-orphan", order_by="ModelPrediction.tier")
    review = relationship("Review", back_populates="case", uselist=False, cascade="all, delete-orphan")
    assignments = relationship("ReviewAssignment", back_populates="case", cascade="all, delete-orphan", order_by="ReviewAssignment.created_at")


class ModelPrediction(Base):
    """Individual Tier 1 or Tier 2 prediction record for a Case."""

    __tablename__ = "model_predictions"

    id = Column(Integer, primary_key=True, index=True)
    case_id = Column(Integer, ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True)
    model_name = Column(String(120), nullable=False)
    model_version = Column(String(64), nullable=False)
    tier = Column(Integer, nullable=False)  # 1 or 2
    predicted_answer = Column(Text, nullable=False)
    confidence = Column(Float, nullable=False)
    signals_json = Column(Text, nullable=False)
    evidence_json = Column(Text, nullable=False)
    latency_ms = Column(Float, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))

    case = relationship("Case", back_populates="predictions")


class Review(Base):
    """Human-in-the-loop review decision (at most one review per case)."""

    __tablename__ = "reviews"

    id = Column(Integer, primary_key=True, index=True)
    case_id = Column(Integer, ForeignKey("cases.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    reviewer_id = Column(Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    decision = Column(String(32), nullable=False)  # approve | edit | reject
    edited_answer = Column(Text, nullable=True)
    rejection_reason = Column(Text, nullable=True)
    note = Column(Text, nullable=False, default="")
    reviewed_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))

    case = relationship("Case", back_populates="review")
    reviewer = relationship("User", back_populates="reviews", foreign_keys=[reviewer_id])


class ReviewAssignment(Base):
    """Persistent history of reviewer claims, releases, and admin assignments/reassignments."""

    __tablename__ = "review_assignments"

    id = Column(Integer, primary_key=True, index=True)
    case_id = Column(Integer, ForeignKey("cases.id", ondelete="CASCADE"), nullable=False, index=True)
    reviewer_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    assigned_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    assignment_type = Column(String(32), nullable=False)  # claim | release | admin_assign | admin_reassign
    note = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), index=True)

    case = relationship("Case", back_populates="assignments")
    reviewer = relationship("User", foreign_keys=[reviewer_id])
    assigned_by = relationship("User", foreign_keys=[assigned_by_id])
