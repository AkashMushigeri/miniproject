"""Pydantic schemas for authentication, QA cases, reviews, analytics, and settings."""

from typing import Literal
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class UserRegisterRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)


class UserLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    role: str
    is_active: bool
    created_at: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_minutes: int
    user: UserResponse


class RoleUpdateRequest(BaseModel):
    role: Literal["USER", "REVIEWER", "ADMIN"]


class MCQOptions(BaseModel):
    A: str = Field(..., min_length=1, max_length=500)
    B: str = Field(..., min_length=1, max_length=500)
    C: str = Field(..., min_length=1, max_length=500)
    D: str = Field(..., min_length=1, max_length=500)


class ConversationTurn(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    answer: str | None = Field(default=None, max_length=4000)
    subject: str | None = Field(default=None, max_length=64)


class AskRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=2000)
    options: MCQOptions | None = None
    subject: str = Field(default="General", min_length=2, max_length=64)
    context: str | None = Field(default=None, max_length=4000)
    conversation_history: list[ConversationTurn] | None = Field(default=None, max_length=10)

    @field_validator("question")
    @classmethod
    def clean_question(cls, v: str) -> str:
        cleaned = " ".join(v.split())
        if len(cleaned) < 3:
            raise ValueError("Question must contain at least 3 characters.")
        return cleaned


class EvidenceItem(BaseModel):
    doc_id: str
    title: str
    source: str
    url: str | None = None
    snippet: str
    score: float


class SignalScores(BaseModel):
    s1: float
    s2: float
    s3: float


class ReviewSummary(BaseModel):
    decision: Literal["approve", "edit", "reject"]
    edited_answer: str | None = None
    note: str
    reviewer: str
    ts: str


class CaseResponse(BaseModel):
    """Case payload compatible with existing frontend Case interface plus evidence and calibration metadata."""

    id: int
    user_id: int
    ts: str
    question: str
    options: MCQOptions | None = None
    subject: str
    tier1_answer: str | None = None
    signals: SignalScores
    score: float
    calibrated_prob: float | None = None
    confidence_label: str = "composite"
    risk_flag: bool
    risk_reason: str | None = None
    emergency_advice: str | None = None
    clarification_needed: bool = False
    is_abstained: bool = False
    route: Literal["direct", "tier2", "human"]
    band: Literal["green", "yellow", "red"]
    status: Literal["answered", "pending", "resolved"]
    tier_used: Literal[1, 2]
    tier2_answer: str | None = None
    tier2_score: float | None = None
    final_answer: str | None = None
    reason: str
    calls: int
    cost_equiv: float | None = None
    latency_ms: float = 0.0
    evidence: list[EvidenceItem] = Field(default_factory=list)
    model_version: str | None = None
    review: ReviewSummary | None = None
    disclaimer: str = (
        "ConfiRoute is an educational AI prototype. It does not provide professional medical diagnosis, "
        "treatment or emergency medical services."
    )


class ReviewDecisionRequest(BaseModel):
    decision: Literal["approve", "edit", "reject"]
    edited_answer: str | None = Field(default=None, max_length=4000)
    note: str = Field(default="", max_length=1000)


class CompareRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=2000)
    options: MCQOptions | None = None
    subject: str = Field(default="General", min_length=2, max_length=64)


class CompareSystemBaseline(BaseModel):
    system_name: str
    answer: str | None
    restricted_for_safety: bool = False
    confidence_displayed: str
    latency_ms: float
    calls: int
    notes: str


class CompareResponse(BaseModel):
    baseline: CompareSystemBaseline
    confiroute: CaseResponse
    summary_banner: str


class SettingsUpdateRequest(BaseModel):
    high_confidence_threshold: float | None = Field(default=None, ge=0.5, le=0.99)
    low_confidence_threshold: float | None = Field(default=None, ge=0.05, le=0.79)
    tier2_accept_threshold: float | None = Field(default=None, ge=0.5, le=0.99)
    alert_esc_pct: int | None = Field(default=None, ge=1, le=100)
    alert_backlog: int | None = Field(default=None, ge=1, le=100)
    alert_repeat_low: int | None = Field(default=None, ge=1, le=20)
