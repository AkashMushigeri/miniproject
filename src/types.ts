export type Band = "green" | "yellow" | "red";
export type Route = "direct" | "tier2" | "human";
export type Status = "answered" | "pending" | "resolved";
export type UserRole = "USER" | "REVIEWER" | "ADMIN";

export interface AuthUser {
  id: number;
  name: string;
  email: string;
  role: UserRole;
  is_active: boolean;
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
  ts: string;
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
  disclaimer?: string;
  review: {
    decision: "approve" | "edit" | "reject";
    edited_answer: string | null;
    note: string;
    reviewer: string;
    ts: string;
  } | null;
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
