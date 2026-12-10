"""Pydantic schemas for authentication, QA cases, reviews, analytics, admin management, and settings."""

from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class UserRegisterRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)


class UserLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)
    portal: Literal["USER", "REVIEWER", "ADMIN"] | None = None


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    role: str
    is_active: bool
    must_change_password: bool = False
    last_login_at: str | None = None
    created_at: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_minutes: int
    user: UserResponse


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)


class PasswordResetConfirmRequest(BaseModel):
    token: str = Field(..., min_length=16, max_length=256)
    new_password: str = Field(..., min_length=8, max_length=128)


class RoleUpdateRequest(BaseModel):
    role: Literal["USER", "REVIEWER", "ADMIN"]


class UserStatusUpdateRequest(BaseModel):
    is_active: bool


class AdminCreateUserRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    email: EmailStr
    role: Literal["USER", "REVIEWER", "ADMIN"] = "REVIEWER"
    password: str | None = Field(default=None, min_length=10, max_length=128)


class AdminCreateUserResponse(BaseModel):
    user: UserResponse
    reset_token: str | None = None
    reset_expires_at: str | None = None
    message: str


class AdminPasswordResetRequest(BaseModel):
    new_password: str | None = Field(default=None, min_length=10, max_length=128)


class AdminPasswordResetResponse(BaseModel):
    message: str
    reset_token: str | None = None
    expires_at: str | None = None


class AdminUserDetailResponse(UserResponse):
    total_cases: int = 0
    pending_cases: int = 0
    total_reviews: int = 0


class AdminUserListResponse(BaseModel):
    items: list[AdminUserDetailResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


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
    conversation_id: int | None = Field(default=None, ge=1)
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
    rejection_reason: str | None = None
    note: str = ""
    reviewer: str
    ts: str


class CaseResponse(BaseModel):
    """Case payload compatible with existing frontend Case interface plus review tracking and evidence metadata."""

    id: int
    user_id: int
    conversation_id: int | None = None
    ts: str
    updated_at: str | None = None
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
    status: Literal["answered", "pending", "under_review", "resolved"]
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
    claimed_by: str | None = None
    claimed_at: str | None = None
    assigned_by: str | None = None
    assigned_at: str | None = None
    submitted_by_name: str | None = None
    submitted_by_email: str | None = None
    review: ReviewSummary | None = None
    disclaimer: str = (
        "ConfiRoute is an educational AI prototype. It does not provide professional medical diagnosis, "
        "treatment or emergency medical services."
    )


class ChatMessageResponse(BaseModel):
    id: int
    conversation_id: int
    case_id: int | None = None
    sender: Literal["user", "assistant", "system"]
    content: str
    created_at: str


class ConversationSummaryResponse(BaseModel):
    id: int
    title: str
    subject: str
    message_count: int
    case_count: int
    created_at: str
    updated_at: str


class ConversationDetailResponse(BaseModel):
    id: int
    title: str
    subject: str
    created_at: str
    updated_at: str
    messages: list[ChatMessageResponse]
    cases: list[CaseResponse]


class RequestReviewPayload(BaseModel):
    reason: str | None = Field(default=None, max_length=500)


class AdminAssignCaseRequest(BaseModel):
    reviewer_id: int = Field(..., ge=1)
    note: str = Field(default="", max_length=500)


class ReviewDecisionRequest(BaseModel):
    decision: Literal["approve", "edit", "reject"]
    edited_answer: str | None = Field(default=None, max_length=4000)
    rejection_reason: str | None = Field(default=None, max_length=1000)
    note: str = Field(default="", max_length=1000)


class ReviewQueuePageResponse(BaseModel):
    items: list[CaseResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class ReviewStatsResponse(BaseModel):
    total_received: int = 0
    total_pending: int
    waiting_unclaimed: int
    under_review: int
    total_reviewed: int
    approved_cases: int
    corrected_cases: int
    rejected_cases: int
    my_reviewed_count: int
    my_claimed_count: int


class ReviewHistoryItem(BaseModel):
    review_id: int
    case_id: int
    question: str
    subject: str
    decision: Literal["approve", "edit", "reject"]
    final_answer: str | None = None
    rejection_reason: str | None = None
    note: str
    reviewer_id: int
    reviewer_name: str
    reviewed_at: str


class ReviewHistoryResponse(BaseModel):
    items: list[ReviewHistoryItem]
    total: int
    page: int
    page_size: int
    total_pages: int


class MyReviewsSummaryResponse(BaseModel):
    total_submitted_for_review: int
    pending: int
    under_review: int
    approved: int
    corrected: int
    rejected: int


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


class ReviewerStatsItem(BaseModel):
    id: int
    name: str
    email: str
    role: str
    is_active: bool
    last_login_at: str | None = None
    currently_under_review: int
    total_reviewed: int
    approved: int
    corrected: int
    rejected: int
    avg_turnaround_minutes: float | None = None
    last_reviewed_at: str | None = None


class AdminReviewersResponse(BaseModel):
    reviewers: list[ReviewerStatsItem]
    summary: dict[str, int]


class AuditLogItem(BaseModel):
    id: int
    user_id: int | None = None
    actor_name: str | None = None
    actor_email: str | None = None
    actor_role: str | None = None
    action: str
    entity_id: str | None = None
    timestamp: str
    metadata: dict[str, Any] | None = None


class AuditLogListResponse(BaseModel):
    items: list[AuditLogItem]
    total: int
    page: int
    page_size: int
    total_pages: int
