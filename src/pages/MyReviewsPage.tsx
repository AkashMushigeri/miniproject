import { useCallback, useEffect, useState } from "react";
import {
  CheckCircle2,
  Clock,
  Eye,
  FileCheck2,
  PenLine,
  RefreshCw,
  Search,
  X,
  XCircle,
} from "lucide-react";
import type { Case, MyReviewsSummary } from "../types";
import { api, ApiError } from "../lib/api";
import MetricCard from "../components/MetricCard";
import VerdictCard from "../components/VerdictCard";

type ReviewFilter = "all" | "pending" | "under_review" | "approved" | "corrected" | "rejected";

function getReviewStatusMeta(c: Case): {
  key: Exclude<ReviewFilter, "all">;
  label: string;
  bg: string;
  border: string;
  color: string;
  icon: React.ReactNode;
} {
  if (c.status === "under_review") {
    return {
      key: "under_review",
      label: "Under Review",
      bg: "var(--amber-tint)",
      border: "var(--amber)",
      color: "#7A5400",
      icon: <Clock size={14} aria-hidden="true" />,
    };
  }
  if (c.status === "pending") {
    return {
      key: "pending",
      label: "Pending",
      bg: "#EAF0F4",
      border: "#9FB8C8",
      color: "var(--ink)",
      icon: <Clock size={14} aria-hidden="true" />,
    };
  }
  if (c.review?.decision === "approve") {
    return {
      key: "approved",
      label: "Approved",
      bg: "var(--green-tint)",
      border: "var(--green)",
      color: "#145339",
      icon: <CheckCircle2 size={14} aria-hidden="true" />,
    };
  }
  if (c.review?.decision === "edit") {
    return {
      key: "corrected",
      label: "Corrected",
      bg: "var(--teal-tint)",
      border: "var(--teal)",
      color: "#0A4F56",
      icon: <PenLine size={14} aria-hidden="true" />,
    };
  }
  return {
    key: "rejected",
    label: "Rejected",
    bg: "var(--red-tint)",
    border: "var(--red)",
    color: "#8D251F",
    icon: <XCircle size={14} aria-hidden="true" />,
  };
}

export default function MyReviewsPage({
  onOpenChat,
}: {
  onOpenChat?: () => void;
}) {
  const [cases, setCases] = useState<Case[]>([]);
  const [summary, setSummary] = useState<MyReviewsSummary | null>(null);
  const [filter, setFilter] = useState<ReviewFilter>("all");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedCase, setSelectedCase] = useState<Case | null>(null);

  const loadData = useCallback(async () => {
    setError(null);
    try {
      const [items, sum] = await Promise.all([
        api.myReviews({ status: filter, q: search.trim() || undefined }),
        api.myReviewsSummary(),
      ]);
      setCases(items);
      setSummary(sum);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load your review statuses.");
    } finally {
      setLoading(false);
    }
  }, [filter, search]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  // Auto-refresh while any submitted review case is still pending or under review
  useEffect(() => {
    const active = cases.some((c) => c.status === "pending" || c.status === "under_review");
    if (!active) return;
    const t = window.setInterval(loadData, 10000);
    return () => window.clearInterval(t);
  }, [cases, loadData]);

  const filters: { key: ReviewFilter; label: string; count?: number }[] = [
    { key: "all", label: "All", count: summary?.total_submitted_for_review },
    { key: "pending", label: "Pending", count: summary?.pending },
    { key: "under_review", label: "Under Review", count: summary?.under_review },
    { key: "approved", label: "Approved", count: summary?.approved },
    { key: "corrected", label: "Corrected", count: summary?.corrected },
    { key: "rejected", label: "Rejected", count: summary?.rejected },
  ];

  return (
    <div className="mx-auto w-full min-w-0" style={{ maxWidth: 1180 }}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="font-serif-display page-title">My Review Status</h1>
          <p className="mt-2 max-w-[66ch] text-[16px]" style={{ color: "var(--muted)" }}>
            Track questions routed to Tier 3 human verification, monitor review progress, and view final approved or corrected responses.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => {
              setLoading(true);
              loadData();
            }}
            className="inline-flex items-center gap-2 rounded-[10px] px-3.5 text-[14px] font-semibold"
            style={{ background: "#fff", color: "var(--ink)", border: "1px solid var(--line)", minHeight: 44 }}
          >
            <RefreshCw size={15} className={loading ? "animate-spin" : ""} aria-hidden="true" />
            Refresh
          </button>
          {onOpenChat && (
            <button
              type="button"
              onClick={onOpenChat}
              className="inline-flex items-center gap-2 rounded-[10px] px-4 text-[14px] font-semibold"
              style={{ background: "var(--teal)", color: "#fff", minHeight: 44 }}
            >
              Ask a question
            </button>
          )}
        </div>
      </div>

      <div className="mt-[26px] flex flex-col gap-5">
        <div className="flex min-w-0 flex-col gap-3 sm:flex-row sm:flex-wrap">
          <MetricCard value={String(summary?.total_submitted_for_review ?? 0)} label="Total sent for review" />
          <MetricCard value={String((summary?.pending ?? 0) + (summary?.under_review ?? 0))} label="Pending / Under review" />
          <MetricCard value={String(summary?.approved ?? 0)} label="Approved" />
          <MetricCard value={String(summary?.corrected ?? 0)} label="Corrected" />
          <MetricCard value={String(summary?.rejected ?? 0)} label="Rejected" />
        </div>

        <div
          className="flex flex-col gap-3 bg-white p-4 sm:flex-row sm:items-center sm:justify-between"
          style={{ border: "1px solid var(--line)", borderRadius: 14 }}
        >
          <div className="flex flex-wrap gap-1.5" role="tablist" aria-label="Filter review status">
            {filters.map((f) => {
              const active = filter === f.key;
              return (
                <button
                  key={f.key}
                  type="button"
                  role="tab"
                  aria-selected={active}
                  onClick={() => setFilter(f.key)}
                  className="rounded-[9px] px-3 text-[13px] font-semibold"
                  style={{
                    background: active ? "var(--ink)" : "var(--paper)",
                    color: active ? "#fff" : "var(--ink)",
                    border: "1px solid var(--line)",
                    minHeight: 38,
                  }}
                >
                  {f.label}
                  {typeof f.count === "number" ? ` (${f.count})` : ""}
                </button>
              );
            })}
          </div>
          <div className="relative min-w-[220px]">
            <Search
              size={15}
              className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2"
              style={{ color: "var(--muted)" }}
              aria-hidden="true"
            />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search question or case ID..."
              aria-label="Search your escalated cases"
              className="w-full rounded-[10px] pl-9 pr-3 text-[14px]"
              style={{ border: "1px solid var(--line)", background: "var(--paper)", minHeight: 42 }}
            />
          </div>
        </div>

        {error && (
          <div
            className="rounded-[10px] px-4 py-3 text-[14px]"
            style={{ background: "var(--red-tint)", border: "1px solid var(--red)", color: "var(--ink)" }}
            role="alert"
          >
            {error}
          </div>
        )}

        {loading && cases.length === 0 ? (
          <div className="bg-white p-8 text-center text-[15px]" style={{ border: "1px solid var(--line)", borderRadius: 14, color: "var(--muted)" }}>
            Loading your review cases…
          </div>
        ) : cases.length === 0 ? (
          <div className="bg-white p-8 text-center" style={{ border: "1px solid var(--line)", borderRadius: 14 }}>
            <FileCheck2 size={32} className="mx-auto mb-2" style={{ color: "var(--muted)" }} aria-hidden="true" />
            <p className="text-[16px] font-medium" style={{ color: "var(--ink)" }}>
              No escalated cases match this filter.
            </p>
            <p className="mt-1 text-[14px]" style={{ color: "var(--muted)" }}>
              Questions routed to Tier 3 human review automatically appear here with live status tracking.
            </p>
          </div>
        ) : (
          <div className="flex flex-col gap-3">
            {cases.map((c) => {
              const badge = getReviewStatusMeta(c);
              const submittedDate = new Date(c.ts).toLocaleString();
              const completedDate = c.review?.ts ? new Date(c.review.ts).toLocaleString() : null;
              return (
                <article
                  key={c.id}
                  className="bg-white p-5"
                  style={{ border: "1px solid var(--line)", borderRadius: 14 }}
                >
                  <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span
                          className="inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-[13px] font-semibold"
                          style={{ background: badge.bg, border: `1px solid ${badge.border}`, color: badge.color }}
                        >
                          {badge.icon}
                          {badge.label}
                        </span>
                        <span className="text-[13px] font-medium" style={{ color: "var(--muted)" }}>
                          Case #{c.id} · {c.subject}
                        </span>
                        {c.risk_flag && (
                          <span
                            className="rounded-full px-2.5 py-0.5 text-[12px] font-medium"
                            style={{ background: "var(--red-tint)", color: "#8D251F", border: "1px solid var(--red)" }}
                          >
                            Safety review
                          </span>
                        )}
                      </div>

                      <h2 className="font-serif-display mt-2 text-[20px]" style={{ color: "var(--ink)", overflowWrap: "break-word" }}>
                        {c.question}
                      </h2>

                      <div className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-[13px]" style={{ color: "var(--muted)" }}>
                        <span>Submitted: {submittedDate}</span>
                        <span>
                          Review completed: {completedDate ?? (c.status === "under_review" ? "In progress" : "Awaiting reviewer")}
                        </span>
                      </div>

                      {c.status === "resolved" && c.review?.decision !== "reject" && c.final_answer && (
                        <div
                          className="mt-3 rounded-[10px] p-3.5"
                          style={{ background: "var(--paper)", border: "1px solid var(--line)" }}
                        >
                          <p className="text-[12px] font-semibold uppercase tracking-wide" style={{ color: "var(--teal)" }}>
                            Final Reviewed Answer
                          </p>
                          <p className="mt-1 text-[15px] leading-relaxed" style={{ color: "var(--ink)", overflowWrap: "break-word" }}>
                            {c.final_answer}
                          </p>
                        </div>
                      )}

                      {c.status === "resolved" && c.review?.decision === "reject" && (
                        <div
                          className="mt-3 rounded-[10px] p-3.5"
                          style={{ background: "var(--red-tint)", border: "1px solid var(--red)" }}
                        >
                          <p className="text-[13px] font-semibold" style={{ color: "#8D251F" }}>
                            Draft rejected by clinical review — no AI answer released.
                          </p>
                          {c.review.rejection_reason && (
                            <p className="mt-1 text-[14px]" style={{ color: "var(--ink)" }}>
                              Reason: {c.review.rejection_reason}
                            </p>
                          )}
                        </div>
                      )}
                    </div>

                    <button
                      type="button"
                      onClick={() => setSelectedCase(c)}
                      className="inline-flex shrink-0 items-center justify-center gap-2 rounded-[10px] px-4 text-[14px] font-semibold"
                      style={{ background: "var(--ink)", color: "#fff", minHeight: 42 }}
                    >
                      <Eye size={15} aria-hidden="true" />
                      Open case
                    </button>
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </div>

      {/* Case detail modal */}
      {selectedCase && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto p-4"
          style={{ background: "rgba(15, 42, 61, 0.58)" }}
          role="dialog"
          aria-modal="true"
          aria-labelledby="case-modal-title"
        >
          <div
            className="my-auto max-h-[90vh] w-full max-w-[820px] overflow-y-auto bg-white p-5 sm:p-6"
            style={{ borderRadius: 18, border: "1px solid var(--line)" }}
          >
            <div className="mb-4 flex items-start justify-between gap-3">
              <div>
                <h2 id="case-modal-title" className="font-serif-display text-[22px]" style={{ color: "var(--ink)" }}>
                  Case #{selectedCase.id} Details
                </h2>
                <p className="text-[13px]" style={{ color: "var(--muted)" }}>
                  Submitted {new Date(selectedCase.ts).toLocaleString()}
                  {selectedCase.review?.ts
                    ? ` · Review completed ${new Date(selectedCase.review.ts).toLocaleString()}`
                    : ""}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setSelectedCase(null)}
                aria-label="Close case details"
                className="inline-flex items-center justify-center rounded-[8px] p-1.5"
                style={{ border: "1px solid var(--line)", color: "var(--ink)", minHeight: 38, minWidth: 38 }}
              >
                <X size={18} />
              </button>
            </div>

            <div className="mb-4 rounded-[12px] p-4" style={{ background: "var(--paper)", border: "1px solid var(--line)" }}>
              <p className="text-[12px] font-semibold uppercase tracking-wide" style={{ color: "var(--muted)" }}>
                Submitted Question ({selectedCase.subject})
              </p>
              <p className="mt-1 text-[16px] font-medium" style={{ color: "var(--ink)" }}>
                {selectedCase.question}
              </p>
              {selectedCase.options && (
                <p className="mt-2 text-[14px]" style={{ color: "var(--muted)" }}>
                  A. {selectedCase.options.A} · B. {selectedCase.options.B} · C. {selectedCase.options.C} · D.{" "}
                  {selectedCase.options.D}
                </p>
              )}
            </div>

            <VerdictCard c={selectedCase} gaugeSize={160} />
          </div>
        </div>
      )}
    </div>
  );
}
