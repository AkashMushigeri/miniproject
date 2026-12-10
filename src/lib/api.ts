import type {
  AdminAnalyticsResponse,
  AdminCreateUserResponse,
  AdminPasswordResetResponse,
  AdminReviewersResponse,
  AdminUserDetail,
  AdminUserListResponse,
  AppSettings,
  AskInput,
  AuditLogListResponse,
  AuthUser,
  Case,
  CompareResponse,
  ConversationDetail,
  ConversationSummary,
  DashboardSummary,
  LoginPortal,
  ModelMetricsResponse,
  MyReviewsSummary,
  ReviewHistoryResponse,
  ReviewQueuePage,
  ReviewStats,
  SystemStatusResponse,
  TokenResponse,
  UserRole,
} from "../types";

const viteEnv = (import.meta as unknown as { env?: Record<string, string | undefined> }).env;
const configuredApiBase = (viteEnv?.VITE_API_BASE_URL || viteEnv?.VITE_API_URL || "")
  .trim()
  .replace(/\/+$/, "");
const isLocalHost =
  typeof window !== "undefined" &&
  (window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1");

export const API_BASE = configuredApiBase || (isLocalHost ? "http://localhost:8000" : "");

const TOKEN_KEY = "confiroute_auth_token";
const USER_KEY = "confiroute_auth_user";

export interface ExamplePrompt {
  key: string;
  label: string;
  question: string;
  options: { A: string; B: string; C: string; D: string } | null;
  subject: string;
}

// Example questions only — clicking them runs real backend ML inference (no preset answers or scores).
export const EXAMPLES: ExamplePrompt[] = [
  {
    key: "easy",
    label: "Factual vitamin question",
    question: "Which vitamin deficiency causes scurvy?",
    options: null,
    subject: "General",
  },
  {
    key: "mcq",
    label: "Four-option medical MCQ",
    question: "Which nerve is most commonly injured in a mid-shaft fracture of the humerus?",
    options: {
      A: "Median nerve",
      B: "Ulnar nerve",
      C: "Radial nerve",
      D: "Axillary nerve",
    },
    subject: "Anatomy",
  },
  {
    key: "diabetes",
    label: "Diabetes overview & symptoms",
    question: "What is diabetes and what are its symptoms?",
    options: null,
    subject: "General",
  },
  {
    key: "highrisk",
    label: "High-risk dosage rule",
    question: "What is the maximum daily dose of paracetamol for an adult?",
    options: null,
    subject: "Pharmacology",
  },
  {
    key: "vague",
    label: "Vague clinical query",
    question: "Which drug is best for the patient?",
    options: null,
    subject: "Pharmacology",
  },
  {
    key: "missing",
    label: "Missing-option MCQ",
    question: "Which vitamin deficiency causes scurvy?",
    options: { A: "Vitamin A", B: "Vitamin B12", C: "Vitamin D", D: "Vitamin K" },
    subject: "General",
  },
];

export const SUBJECTS = [
  "General",
  "Medicine",
  "Pharmacology",
  "Surgery",
  "Pediatrics",
  "Anatomy",
  "Physiology",
];

export function getStoredToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function getStoredUser(): AuthUser | null {
  try {
    const raw = localStorage.getItem(USER_KEY);
    return raw ? (JSON.parse(raw) as AuthUser) : null;
  } catch {
    return null;
  }
}

export function saveSession(token: string, user: AuthUser): void {
  localStorage.setItem(TOKEN_KEY, token);
  localStorage.setItem(USER_KEY, JSON.stringify(user));
}

export function clearSession(): void {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(USER_KEY);
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

function buildQuery(params: Record<string, string | number | boolean | undefined | null>): string {
  const sp = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && String(v) !== "") {
      sp.set(k, String(v));
    }
  });
  const s = sp.toString();
  return s ? `?${s}` : "";
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  if (!API_BASE) {
    throw new ApiError(
      "Backend API URL is not configured. Set VITE_API_BASE_URL in environment variables.",
      0
    );
  }
  const token = getStoredToken();
  const headers = new Headers(init.headers);
  if (!headers.has("Content-Type") && init.body && typeof init.body === "string") {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const resp = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (!resp.ok) {
    let msg = `Request failed (${resp.status})`;
    try {
      const data = await resp.json();
      if (typeof data?.detail === "string") msg = data.detail;
      else if (Array.isArray(data?.detail)) {
        msg = data.detail.map((d: { msg?: string }) => d.msg || "").filter(Boolean).join("; ") || msg;
      }
    } catch {
      /* ignore */
    }
    throw new ApiError(msg, resp.status);
  }
  return (await resp.json()) as T;
}

export const api = {
  health: () => request<{ status: string }>("/api/health"),
  ready: () => request<{ status: string; kb_documents: number }>("/api/ready"),

  register: (name: string, email: string, password: string) =>
    request<TokenResponse>("/api/auth/register", {
      method: "POST",
      body: JSON.stringify({ name, email, password }),
    }),

  login: (email: string, password: string, portal?: LoginPortal) =>
    request<TokenResponse>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password, portal: portal ?? null }),
    }),

  logout: () => request<{ message: string }>("/api/auth/logout", { method: "POST" }),
  me: () => request<AuthUser>("/api/auth/me"),

  changePassword: (current_password: string, new_password: string) =>
    request<{ message: string }>("/api/auth/change-password", {
      method: "POST",
      body: JSON.stringify({ current_password, new_password }),
    }),

  confirmPasswordReset: (token: string, new_password: string) =>
    request<{ message: string }>("/api/auth/reset-password/confirm", {
      method: "POST",
      body: JSON.stringify({ token, new_password }),
    }),

  ask: (input: AskInput) =>
    request<Case>("/api/ask", {
      method: "POST",
      body: JSON.stringify(input),
    }),

  listCases: () => request<Case[]>("/api/cases"),
  history: () => request<Case[]>("/api/history"),
  getCase: (id: number) => request<Case>(`/api/cases/${id}`),
  requestCaseReview: (id: number, reason?: string) =>
    request<Case>(`/api/cases/${id}/request-review`, {
      method: "POST",
      body: JSON.stringify({ reason: reason ?? null }),
    }),
  listConversations: () => request<ConversationSummary[]>("/api/conversations"),
  getConversation: (id: number) => request<ConversationDetail>(`/api/conversations/${id}`),

  myReviews: (params: { status?: string; q?: string } = {}) =>
    request<Case[]>(`/api/my-reviews${buildQuery(params)}`),
  myReviewsSummary: () => request<MyReviewsSummary>("/api/my-reviews/summary"),

  reviewQueue: () => request<Case[]>("/api/review/queue"),
  reviewCases: (params: {
    status?: string;
    subject?: string;
    band?: string;
    risk_only?: boolean;
    search?: string;
    page?: number;
    page_size?: number;
  } = {}) => request<ReviewQueuePage>(`/api/review/cases${buildQuery(params)}`),
  reviewStats: () => request<ReviewStats>("/api/review/stats"),
  reviewHistory: (params: { mine_only?: boolean; decision?: string; page?: number; page_size?: number } = {}) =>
    request<ReviewHistoryResponse>(`/api/review/history${buildQuery(params)}`),
  claimReviewCase: (id: number) =>
    request<Case>(`/api/review/${id}/claim`, { method: "POST" }),
  releaseReviewCase: (id: number) =>
    request<Case>(`/api/review/${id}/release`, { method: "POST" }),
  submitReview: (
    id: number,
    decision: "approve" | "edit" | "reject",
    edited_answer: string | null,
    note: string,
    rejection_reason?: string | null
  ) =>
    request<Case>(`/api/review/${id}`, {
      method: "POST",
      body: JSON.stringify({ decision, edited_answer, note, rejection_reason: rejection_reason ?? null }),
    }),

  compare: (question: string, options: AskInput["options"], subject: string) =>
    request<CompareResponse>("/api/compare", {
      method: "POST",
      body: JSON.stringify({ question, options, subject }),
    }),

  dashboardSummary: () => request<DashboardSummary>("/api/dashboard/summary"),
  modelInfo: () => request<Record<string, unknown>>("/api/model/info"),
  modelMetrics: () => request<ModelMetricsResponse>("/api/model/metrics"),

  getSettings: () => request<AppSettings>("/api/settings"),
  updateSettings: (updates: Partial<AppSettings>) =>
    request<AppSettings>("/api/settings", {
      method: "PATCH",
      body: JSON.stringify(updates),
    }),

  // Admin endpoints
  listUsers: (params: { search?: string; role?: string } = {}) =>
    request<AuthUser[]>(`/api/admin/users${buildQuery(params)}`),
  listUsersDirectory: (params: {
    search?: string;
    role?: string;
    status?: string;
    page?: number;
    page_size?: number;
  } = {}) => request<AdminUserListResponse>(`/api/admin/users/directory${buildQuery(params)}`),
  getUserDetail: (userId: number) => request<AdminUserDetail>(`/api/admin/users/${userId}`),
  createAdminUser: (payload: { name: string; email: string; role: UserRole; password?: string | null }) =>
    request<AdminCreateUserResponse>("/api/admin/users", {
      method: "POST",
      body: JSON.stringify({
        name: payload.name,
        email: payload.email,
        role: payload.role,
        password: payload.password || null,
      }),
    }),
  updateUserRole: (userId: number, role: UserRole) =>
    request<AuthUser>(`/api/admin/users/${userId}/role`, {
      method: "PATCH",
      body: JSON.stringify({ role }),
    }),
  updateUserStatus: (userId: number, is_active: boolean) =>
    request<AuthUser>(`/api/admin/users/${userId}/status`, {
      method: "PATCH",
      body: JSON.stringify({ is_active }),
    }),
  resetUserPassword: (userId: number, new_password?: string | null) =>
    request<AdminPasswordResetResponse>(`/api/admin/users/${userId}/reset-password`, {
      method: "POST",
      body: JSON.stringify({ new_password: new_password || null }),
    }),
  adminReviewers: () => request<AdminReviewersResponse>("/api/admin/reviewers"),
  adminCases: (params: {
    route?: string;
    status?: string;
    subject?: string;
    reviewer_id?: number;
    search?: string;
    page?: number;
    page_size?: number;
  } = {}) => request<ReviewQueuePage>(`/api/admin/cases${buildQuery(params)}`),
  adminAssignCase: (caseId: number, reviewerId: number, note?: string) =>
    request<Case>(`/api/admin/cases/${caseId}/assign`, {
      method: "POST",
      body: JSON.stringify({ reviewer_id: reviewerId, note: note ?? "" }),
    }),
  adminAnalytics: () => request<AdminAnalyticsResponse>("/api/admin/analytics"),
  adminAuditLogs: (params: {
    action?: string;
    user_id?: number;
    search?: string;
    page?: number;
    page_size?: number;
  } = {}) => request<AuditLogListResponse>(`/api/admin/audit-logs${buildQuery(params)}`),
  adminSystemStatus: () => request<SystemStatusResponse>("/api/admin/system-status"),

  async downloadExportCsv(): Promise<void> {
    if (!API_BASE) {
      throw new ApiError(
        "Backend API URL is not configured. Set VITE_API_BASE_URL in environment variables.",
        0
      );
    }
    const token = getStoredToken();
    const resp = await fetch(`${API_BASE}/api/dashboard/export`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!resp.ok) {
      throw new ApiError("Could not export CSV.", resp.status);
    }
    const blob = await resp.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "confiroute_results.csv";
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },
};

export function downloadSafeCSV(filename: string, rows: Record<string, unknown>[]) {
  if (rows.length === 0) return;
  const headers = Object.keys(rows[0]);
  const esc = (v: unknown) => {
    let s = v === null || v === undefined ? "" : String(v);
    if (s && ["=", "+", "-", "@", "\t", "\r"].includes(s[0])) {
      s = `'${s}`;
    }
    if (s.includes(",") || s.includes('"') || s.includes("\n")) {
      return `"${s.replace(/"/g, '""')}"`;
    }
    return s;
  };
  const lines = [headers.join(","), ...rows.map((r) => headers.map((h) => esc(r[h])).join(","))];
  const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
