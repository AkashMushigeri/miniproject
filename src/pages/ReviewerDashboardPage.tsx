import { useCallback, useEffect, useState } from "react";
import { ArrowRight, CheckCircle2, Clock, Eye, Inbox, Play, RefreshCw, X } from "lucide-react";
import type { AuthUser, Case, ReviewHistoryItem, ReviewStats } from "../types";
import { api, ApiError } from "../lib/api";
import MetricCard from "../components/MetricCard";

export default function ReviewerDashboardPage({
  user,
  onOpenQueue,
  onCaseUpdated,
}: {
  user: AuthUser;
  onOpenQueue: () => void;
  onCaseUpdated?: () => void;
}) {
  const [stats, setStats] = useState<ReviewStats | null>(null);
  const [pendingCases, setPendingCases] = useState<Case[]>([]);
  const [history, setHistory] = useState<ReviewHistoryItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [inspectCase, setInspectCase] = useState<Case | null>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      const [s, qPage, hist] = await Promise.all([
        api.reviewStats(),
        api.reviewCases({ status: "open", page: 1, page_size: 6 }),
        api.reviewHistory({ page: 1, page_size: 8 }),
      ]);
      setStats(s);
      setPendingCases(qPage.items);
      setHistory(hist.items);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load reviewer dashboard.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleClaim = async (caseId: number) => {
    try {
      await api.claimReviewCase(caseId);
      await load();
      onCaseUpdated?.();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not claim case.");
    }
  };

  return (
    <div className="mx-auto w-full min-w-0" style={{ maxWidth: 1180 }}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="font-serif-display page-title">Reviewer Dashboard</h1>
          <p className="mt-2 max-w-[66ch] text-[16px]" style={{ color: "var(--muted)" }}>
            Signed in as <strong>{user.name}</strong> ({user.role}). Monitor escalated cases, claim pending reviews, and track verification outcomes.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => {
              setLoading(true);
              load();
            }}
            className="inline-flex items-center gap-2 rounded-[10px] px-3.5 text-[14px] font-semibold"
            style={{ background: "#fff", color: "var(--ink)", border: "1px solid var(--line)", minHeight: 44 }}
          >
            <RefreshCw size={15} className={loading ? "animate-spin" : ""} aria-hidden="true" />
            Refresh
          </button>
          <button
            type="button"
            onClick={onOpenQueue}
            className="inline-flex items-center gap-2 rounded-[10px] px-4 text-[14px] font-semibold"
            style={{ background: "var(--teal)", color: "#fff", minHeight: 44 }}
          >
            <Inbox size={16} aria-hidden="true" />
            Open Review Queue
          </button>
        </div>
      </div>

      {error && (
        <div
          className="mt-5 rounded-[10px] px-4 py-3 text-[14px]"
          style={{ background: "var(--red-tint)", border: "1px solid var(--red)", color: "var(--ink)" }}
          role="alert"
        >
          {error}
        </div>
      )}

      <div className="mt-[26px] flex flex-col gap-6">
        {/* KPI cards */}
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <MetricCard value={stats ? String(stats.total_received) : "—"} label="Total queries received" />
          <MetricCard value={stats ? String(stats.waiting_unclaimed) : "—"} label="Pending review (unclaimed)" />
          <MetricCard value={stats ? String(stats.under_review) : "—"} label="In-progress (under review)" />
          <MetricCard value={stats ? String(stats.total_reviewed) : "—"} label="Completed reviews" />
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
          <MetricCard value={stats ? String(stats.approved_cases) : "—"} label="Approved responses" />
          <MetricCard value={stats ? String(stats.corrected_cases) : "—"} label="Corrected responses" />
          <MetricCard value={stats ? String(stats.rejected_cases) : "—"} label="Rejected responses" />
          <MetricCard value={stats ? String(stats.my_reviewed_count) : "—"} label="Completed by you" />
        </div>

        {/* Global Pending Review Queue Preview */}
        <section
          className="bg-white p-5"
          style={{ border: "1px solid var(--line)", borderRadius: 14 }}
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="font-serif-display section-title">Global Pending Review Queue</h2>
              <p className="text-[14px]" style={{ color: "var(--muted)" }}>
                Cases awaiting clinical verification or currently claimed for review.
              </p>
            </div>
            <button
              type="button"
              onClick={onOpenQueue}
              className="inline-flex items-center gap-1.5 text-[14px] font-semibold underline"
              style={{ color: "var(--teal)", minHeight: 36 }}
            >
              View full queue
              <ArrowRight size={15} aria-hidden="true" />
            </button>
          </div>

          {pendingCases.length === 0 ? (
            <div className="mt-4 rounded-[10px] p-6 text-center" style={{ background: "var(--paper)", border: "1px dashed var(--line)" }}>
              <CheckCircle2 size={26} className="mx-auto mb-1.5" style={{ color: "var(--green)" }} aria-hidden="true" />
              <p className="text-[15px] font-medium" style={{ color: "var(--ink)" }}>
                No pending cases right now.
              </p>
            </div>
          ) : (
            <div className="mt-4 flex flex-col gap-3">
              {pendingCases.map((c) => (
                <div
                  key={c.id}
                  className="flex flex-col gap-3 rounded-[12px] p-4 sm:flex-row sm:items-center sm:justify-between"
                  style={{ background: "var(--paper)", border: "1px solid var(--line)" }}
                >
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2 text-[12px]">
                      <span
                        className="inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 font-semibold"
                        style={{
                          background: c.status === "under_review" ? "var(--amber-tint)" : "#EAF0F4",
                          color: "var(--ink)",
                          border: "1px solid var(--line)",
                        }}
                      >
                        <Clock size={12} aria-hidden="true" />
                        {c.status === "under_review"
                          ? `Under Review${c.claimed_by ? ` (${c.claimed_by})` : ""}`
                          : "Pending"}
                      </span>
                      <span style={{ color: "var(--muted)" }}>
                        Case #{c.id} · {c.subject} · Confidence {c.score.toFixed(2)}
                      </span>
                      {c.risk_flag && (
                        <span
                          className="rounded-full px-2 py-0.5 font-semibold"
                          style={{ background: "var(--red-tint)", color: "#8D251F" }}
                        >
                          High-risk
                        </span>
                      )}
                    </div>
                    <p className="mt-1.5 text-[15px] font-medium" style={{ color: "var(--ink)", overflowWrap: "break-word" }}>
                      {c.question}
                    </p>
                  </div>
                  <div className="flex shrink-0 gap-2">
                    <button
                      type="button"
                      onClick={() => setInspectCase(c)}
                      className="inline-flex items-center gap-1.5 rounded-[9px] px-3 text-[13px] font-semibold"
                      style={{ background: "#fff", color: "var(--ink)", border: "1px solid var(--line)", minHeight: 40 }}
                    >
                      <Eye size={14} aria-hidden="true" />
                      Details
                    </button>
                    {c.status === "pending" && (
                      <button
                        type="button"
                        onClick={() => handleClaim(c.id)}
                        className="inline-flex items-center gap-1.5 rounded-[9px] px-3 text-[13px] font-semibold"
                        style={{ background: "#fff", color: "var(--ink)", border: "1px solid var(--line)", minHeight: 40 }}
                      >
                        <Play size={14} aria-hidden="true" />
                        Start Review
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={onOpenQueue}
                      className="inline-flex items-center gap-1.5 rounded-[9px] px-3.5 text-[13px] font-semibold"
                      style={{ background: "var(--teal)", color: "#fff", minHeight: 40 }}
                    >
                      Review
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* Recent Reviewer Activity History */}
        <section
          className="table-scroll bg-white p-5"
          style={{ border: "1px solid var(--line)", borderRadius: 14 }}
        >
          <h2 className="font-serif-display section-title">Recent Reviewer Activity</h2>
          <p className="mt-1 text-[14px]" style={{ color: "var(--muted)" }}>
            Audit-logged decisions recorded across the review team.
          </p>

          {history.length === 0 ? (
            <p className="mt-4 text-[14px]" style={{ color: "var(--muted)" }}>
              No completed reviews yet.
            </p>
          ) : (
            <table className="mt-4 w-full min-w-[720px] text-left text-[14px]">
              <thead>
                <tr style={{ borderBottom: "1px solid var(--line)", color: "var(--muted)" }}>
                  <th className="py-2.5 pr-4 font-medium">Case</th>
                  <th className="py-2.5 pr-4 font-medium">Question</th>
                  <th className="py-2.5 pr-4 font-medium">Decision</th>
                  <th className="py-2.5 pr-4 font-medium">Reviewer</th>
                  <th className="py-2.5 pr-4 font-medium">Notes / Reason</th>
                  <th className="py-2.5 font-medium">Timestamp</th>
                </tr>
              </thead>
              <tbody>
                {history.map((item) => (
                  <tr key={item.review_id} style={{ borderBottom: "1px solid #EAF0F4" }}>
                    <td className="py-2.5 pr-4 tabular-nums font-medium">#{item.case_id}</td>
                    <td className="max-w-[260px] py-2.5 pr-4" style={{ overflowWrap: "break-word" }}>
                      {item.question}
                    </td>
                    <td className="py-2.5 pr-4 font-semibold">
                      {item.decision === "approve"
                        ? "Approved"
                        : item.decision === "edit"
                          ? "Corrected"
                          : "Rejected"}
                    </td>
                    <td className="py-2.5 pr-4">{item.reviewer_name}</td>
                    <td className="max-w-[200px] py-2.5 pr-4" style={{ color: "var(--muted)", overflowWrap: "break-word" }}>
                      {item.rejection_reason || item.note || "—"}
                    </td>
                    <td className="whitespace-nowrap py-2.5" style={{ color: "var(--muted)" }}>
                      {new Date(item.reviewed_at).toLocaleString()}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      </div>

      {inspectCase && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto p-4"
          style={{ background: "rgba(15, 42, 61, 0.58)" }}
          role="dialog"
          aria-modal="true"
        >
          <div className="my-auto max-h-[90vh] w-full max-w-[740px] overflow-y-auto bg-white p-6" style={{ borderRadius: 16, border: "1px solid var(--line)" }}>
            <div className="flex items-start justify-between gap-2">
              <div>
                <h2 className="font-serif-display text-[22px]" style={{ color: "var(--ink)" }}>
                  Case #{inspectCase.id} Details
                </h2>
                <p className="text-[13px]" style={{ color: "var(--muted)" }}>
                  {inspectCase.subject} · Confidence {inspectCase.score.toFixed(2)} · Status: {inspectCase.status}
                  {inspectCase.claimed_by ? ` (${inspectCase.claimed_by})` : ""}
                </p>
              </div>
              <button type="button" onClick={() => setInspectCase(null)} aria-label="Close" style={{ minHeight: 36, minWidth: 36 }}>
                <X size={18} />
              </button>
            </div>
            <div className="mt-4 space-y-3 text-[14px]">
              <div className="rounded-[10px] p-3.5" style={{ background: "var(--paper)", border: "1px solid var(--line)" }}>
                <div className="text-[12px] font-semibold uppercase" style={{ color: "var(--muted)" }}>Submitted Question</div>
                <div className="mt-1 font-medium" style={{ color: "var(--ink)" }}>{inspectCase.question}</div>
              </div>
              <div className="rounded-[10px] p-3.5" style={{ background: "var(--paper)", border: "1px solid var(--line)" }}>
                <div className="text-[12px] font-semibold uppercase" style={{ color: "var(--muted)" }}>Original Chatbot Response</div>
                <div className="mt-1 whitespace-pre-wrap" style={{ color: "var(--ink)" }}>
                  {inspectCase.tier2_answer ?? inspectCase.tier1_answer ?? "No draft generated"}
                </div>
              </div>
              <p style={{ color: "var(--muted)" }}>
                <strong>Routing reason:</strong> {inspectCase.reason}
              </p>
            </div>
            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setInspectCase(null)}
                className="rounded-[10px] px-4 text-[14px] font-semibold"
                style={{ border: "1px solid var(--line)", minHeight: 42 }}
              >
                Close
              </button>
              <button
                type="button"
                onClick={() => {
                  setInspectCase(null);
                  onOpenQueue();
                }}
                className="rounded-[10px] px-4 text-[14px] font-semibold"
                style={{ background: "var(--teal)", color: "#fff", minHeight: 42 }}
              >
                Open in Review Queue
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
