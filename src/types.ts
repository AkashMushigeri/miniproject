export type Band = "green" | "yellow" | "red";
export type Route = "direct" | "tier2" | "human";
export type Status = "answered" | "pending" | "under_review" | "resolved";
export type UserRole = "USER" | "REVIEWER" | "ADMIN";
export type LoginPortal = "USER" | "REVIEWER" | "ADMIN";

export interface AuthUser {
  id: number;
  name: string;
  email: string;
  role: UserRole;
  is_active: boolean;
  must_change_password?: boolean;
  last_login_at?: string | null;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in_minutes: number;
  user: AuthUser;
}

export interface EvidenceItem {
  doc_id: string;
  title: string;
  source: string;
  url: string | null;
  snippet: string;
  score: number;
}

export interface Case {
  id: number;
  user_id?: number;
  conversation_id?: number | null;
  ts: string;
  updated_at?: string;
  question: string;
  options: { A: string; B: string; C: string; D: string } | null;
  subject: string;
  tier1_answer: string | null;
  signals: { s1: number; s2: number; s3: number };
  score: number;
  calibrated_prob?: number | null;
  confidence_label?: string;
  risk_flag: boolean;
  risk_reason: string | null;
  emergency_advice?: string | null;
  clarification_needed?: boolean;
  is_abstained?: boolean;
  route: Route;
  band: Band;
  status: Status;
  tier_used: 1 | 2;
  tier2_answer: string | null;
  tier2_score: number | null;
  final_answer: string | null;
  reason: string;
  calls: number;
  cost_equiv: number | null;
  latency_ms?: number;
  evidence?: EvidenceItem[];
  model_version?: string | null;
  claimed_by?: string | null;
  claimed_at?: string | null;
  assigned_by?: string | null;
  assigned_at?: string | null;
  submitted_by_name?: string | null;
  submitted_by_email?: string | null;
  disclaimer?: string;
  review: {
    decision: "approve" | "edit" | "reject";
    edited_answer: string | null;
    rejection_reason?: string | null;
    note: string;
    reviewer: string;
    ts: string;
  } | null;
}

export interface ChatMessageItem {
  id: number;
  conversation_id: number;
  case_id?: number | null;
  sender: "user" | "assistant" | "system";
  content: string;
  created_at: string;
}

export interface ConversationSummary {
  id: number;
  title: string;
  subject: string;
  message_count: number;
  case_count: number;
  created_at: string;
  updated_at: string;
}

export interface ConversationDetail {
  id: number;
  title: string;
  subject: string;
  created_at: string;
  updated_at: string;
  messages: ChatMessageItem[];
  cases: Case[];
}

export interface ConversationTurn {
  question: string;
  answer?: string | null;
  subject?: string | null;
}

export interface AskInput {
  question: string;
  options: { A: string; B: string; C: string; D: string } | null;
  subject: string;
  context?: string | null;
  conversation_id?: number | null;
  conversation_history?: ConversationTurn[];
}

export interface CompareResponse {
  baseline: {
    system_name: string;
    answer: string | null;
    restricted_for_safety: boolean;
    confidence_displayed: string;
    latency_ms: number;
    calls: number;
    notes: string;
  };
  confiroute: Case;
  summary_banner: string;
}

export interface DashboardSummary {
  scope: "personal" | "global";
  total_questions: number;
  direct_answers: number;
  tier2_verifications: number;
  human_escalations: number;
  pending_reviews: number;
  completed_reviews: number;
  average_confidence: number;
  average_latency_ms: number;
  average_model_calls: number;
}

export interface MyReviewsSummary {
  total_submitted_for_review: number;
  pending: number;
  under_review: number;
  approved: number;
  corrected: number;
  rejected: number;
}

export interface ReviewStats {
  total_received: number;
  total_pending: number;
  waiting_unclaimed: number;
  under_review: number;
  total_reviewed: number;
  approved_cases: number;
  corrected_cases: number;
  rejected_cases: number;
  my_reviewed_count: number;
  my_claimed_count: number;
}

export interface ReviewQueuePage {
  items: Case[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface ReviewHistoryItem {
  review_id: number;
  case_id: number;
  question: string;
  subject: string;
  decision: "approve" | "edit" | "reject";
  final_answer: string | null;
  rejection_reason?: string | null;
  note: string;
  reviewer_id: number;
  reviewer_name: string;
  reviewed_at: string;
}

export interface ReviewHistoryResponse {
  items: ReviewHistoryItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface BenchmarkRow {
  dataset: string;
  setup: string;
  n_total: number;
  n_released: number;
  accuracy_all: number;
  accuracy_released: number;
  coverage: number;
  escalation_rate: number;
  abstention_rate: number;
  UCER: number;
  high_conf_wrong_count: number;
  precision_macro: number;
  recall_macro: number;
  f1_macro: number;
  brier_score: number;
  ece: number;
  avg_latency_ms: number;
}

export interface ModelMetricsResponse {
  available: boolean;
  detail?: string;
  generated_at?: string;
  ucer_definition?: string;
  main_results?: BenchmarkRow[];
  pubmedqa_test?: { n_test: number; accuracy: number; macro_f1: number };
  calibration_metrics?: Record<string, number>;
}

export interface AppSettings {
  high_confidence_threshold: number;
  low_confidence_threshold: number;
  tier2_accept_threshold: number;
  alert_esc_pct: number;
  alert_backlog: number;
  alert_repeat_low: number;
}

export interface AdminUserDetail extends AuthUser {
  total_cases: number;
  pending_cases: number;
  total_reviews: number;
}

export interface AdminUserListResponse {
  items: AdminUserDetail[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface AdminCreateUserResponse {
  user: AuthUser;
  reset_token?: string | null;
  reset_expires_at?: string | null;
  message: string;
}

export interface AdminPasswordResetResponse {
  message: string;
  reset_token?: string | null;
  expires_at?: string | null;
}

export interface ReviewerStatsItem {
  id: number;
  name: string;
  email: string;
  role: string;
  is_active: boolean;
  last_login_at?: string | null;
  currently_under_review: number;
  total_reviewed: number;
  approved: number;
  corrected: number;
  rejected: number;
  avg_turnaround_minutes?: number | null;
  last_reviewed_at?: string | null;
}

export interface AdminReviewersResponse {
  reviewers: ReviewerStatsItem[];
  summary: {
    total_reviewers: number;
    active_reviewers: number;
    pending_unclaimed: number;
    under_review: number;
    total_completed: number;
  };
}

export interface AdminAnalyticsResponse {
  users: {
    total: number;
    active: number;
    inactive: number;
    by_role: { USER: number; REVIEWER: number; ADMIN: number };
  };
  questions: {
    total: number;
    tier1_direct: number;
    tier2_verified: number;
    tier3_human: number;
    risk_flagged: number;
    average_confidence: number;
  };
  reviews: {
    total_pending: number;
    waiting: number;
    under_review: number;
    total_completed: number;
    approved: number;
    corrected: number;
    rejected: number;
  };
  confidence_histogram: { bin: string; count: number }[];
  subject_breakdown: { subject: string; total: number; direct: number; tier2: number; human: number; avg_score: number }[];
  daily_usage: { date: string; total: number; direct: number; tier2: number; human: number }[];
  monthly_usage: { month: string; total: number; direct: number; tier2: number; human: number }[];
}

export interface AuditLogItem {
  id: number;
  user_id?: number | null;
  actor_name?: string | null;
  actor_email?: string | null;
  actor_role?: string | null;
  action: string;
  entity_id?: string | null;
  timestamp: string;
  metadata?: Record<string, unknown> | null;
}

export interface AuditLogListResponse {
  items: AuditLogItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface SystemStatusResponse {
  service: string;
  app_env: string;
  schema_version: string;
  database: { connected: boolean; dialect: string; error?: string | null };
  ml_models: {
    loaded: boolean;
    load_error?: string | null;
    kb_documents: number;
    tier1_model?: string | null;
    tier2_model?: string | null;
    calibrated: boolean;
  };
  security: {
    jwt_algorithm: string;
    token_expire_minutes: number;
    using_default_dev_jwt_secret: boolean;
    revoked_tokens_count: number;
    audit_logs_count: number;
  };
}
