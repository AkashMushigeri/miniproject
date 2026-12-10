import { useCallback, useEffect, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, Download, Search } from "lucide-react";
import type { Case, ReviewHistoryItem, ReviewStats } from "../types";
import MetricCard from "../components/MetricCard";
import ReviewCaseCard from "./ReviewCaseCard";
import { SUBJECTS, api, ApiError, downloadSafeCSV } from "../lib/api";

type TabKey = "waiting" | "resolved" | "history" | "log";

export default function ReviewQueuePage({
  cases,
  reviewer,
  onReview,
}: {
  cases: Case[];
  reviewer: string;
  onReview: (
    id: number,
    d: "approve" | "edit" | "reject",
    edited: string | null,
    note: string,
    rejectionReason?: string | null
  ) => Promise<void>;
}) {
  const [tab, setTab] = useState<TabKey>("waiting");
  const [toast, setToast] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [stats, setStats] = useState<ReviewStats | null>(null);

  // Server-side pagination & filtering state
  const [statusFilter, setStatusFilter] = useState<string>("open");
  const [subjectFilter, setSubjectFilter] = useState<string>("all");
  const [search, setSearch] = useState<string>("");
  const [page, setPage] = useState<number>(1);
  const [pagedCases, setPagedCases] = useState<Case[]>([]);
  const [totalCases, setTotalCases] = useState<number>(0);
  const [totalPages, setTotalPages] = useState<number>(1);

  // Reviewer history state
  const [historyItems, setHistoryItems] = useState<ReviewHistoryItem[]>([]);
  const [mineOnly, setMineOnly] = useState<boolean>(false);
  const [historyPage, setHistoryPage] = useState<number>(1);
  const [historyTotalPages, setHistoryTotalPages] = useState<number>(1);

  const tabRefs = useRef<(HTMLButtonElement | null)[]>([]);

  const loadQueueData = useCallback(async () => {
    setError(null);
    try {
      const effectiveStatus = tab === "waiting" ? statusFilter : "resolved";
      const [s, qPage] = await Promise.all([
        api.reviewStats(),
        api.reviewCases({
          status: effectiveStatus,
          subject: subjectFilter === "all" ? undefined : subjectFilter,
          search: search.trim() || undefined,
          page,
          page_size: 10,
        }),
      ]);
      setStats(s);
      setPagedCases(qPage.items);
      setTotalCases(qPage.total);
      setTotalPages(qPage.total_pages);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load review queue.");
    }
  }, [tab, statusFilter, subjectFilter, search, page]);

  const loadHistory = useCallback(async () => {
    try {
      const res = await api.reviewHistory({ mine_only: mineOnly, page: historyPage, page_size: 15 });
      setHistoryItems(res.items);
      setHistoryTotalPages(res.total_pages);
    } catch {
      /* handled by parent */
    }
  }, [mineOnly, historyPage]);

  useEffect(() => {
    loadQueueData();
  }, [loadQueueData, cases.length]);

  useEffect(() => {
    if (tab === "history") {
      loadHistory();
    }
  }, [tab, loadHistory]);

  const handleCardAction = async (
    id: number,
    d: "approve" | "edit" | "reject",
    edited: string | null,
    note: string,
    rejectionReason?: string | null
  ) => {
    await onReview(id, d, edited, note, rejectionReason);
    setToast(`Case ${id} ${d === "approve" ? "approved" : d === "edit" ? "corrected" : "rejected"} — saved to database.`);
    await loadQueueData();
  };

  const handleClaim = async (id: number) => {
    await api.claimReviewCase(id);
    setToast(`Case ${id} marked Under Review.`);
    await loadQueueData();
  };

  const handleRelease = async (id: number) => {
    await api.releaseReviewCase(id);
    setToast(`Case ${id} returned to Pending queue.`);
    await loadQueueData();
  };

  const resolvedAll = cases.filter((c) => c.status === "resolved").sort((a, b) => +new Date(b.ts) - +new Date(a.ts));
  const corrections = resolvedAll.filter((c) => c.review && (c.review.decision === "edit" || c.review.decision === "reject"));

  const tabs: { k: TabKey; label: string }[] = [
    { k: "waiting", label: `Pending Queue (${stats?.total_pending ?? cases.filter((c) => c.status === "pending" || c.status === "under_review").length})` },
    { k: "resolved", label: `Resolved (${stats?.total_reviewed ?? resolvedAll.length})` },
    { k: "history", label: "Reviewer Activity History" },
    { k: "log", label: "Corrections Log" },
  ];

  const onTabKeyDown = (e: React.KeyboardEvent, index: number) => {
    let next: number | null = null;
    if (e.key === "ArrowRight") next = (index + 1) % tabs.length;
    else if (e.key === "ArrowLeft") next = (index - 1 + tabs.length) % tabs.length;
    else if (e.key === "Home") next = 0;
    else if (e.key === "End") next = tabs.length - 1;
    if (next !== null) {
      e.preventDefault();
      setTab(tabs[next].k);
      tabRefs.current[next]?.focus();
    }
  };

  const downloadCorrections = () => {
    downloadSafeCSV(
      "corrections.csv",
      corrections.map((c) => ({
        id: c.id,
        question: c.question,
        ai_draft: c.tier2_answer ?? c.tier1_answer ?? "",
        score: c.score.toFixed(2),
        decision: c.review?.decision ?? "",
        final_answer: c.final_answer ?? "",
        rejection_reason: c.review?.rejection_reason ?? "",
        reviewer: c.review?.reviewer ?? "",
        note: c.review?.note ?? "",
        ts: c.review?.ts ?? c.ts,
      }))
    );
  };

  return (
    <div className="mx-auto w-full min-w-0" style={{ maxWidth: 1180 }}>
      <h1 className="font-serif-display page-title">Review Queue</h1>
      <p className="mt-2 max-w-[66ch] text-[16px]" style={{ color: "var(--muted)" }}>
        Global Tier 3 human-in-the-loop review queue. Claim cases, inspect AI confidence and evidence, and approve, correct, or reject with an audit trail.
      </p>

      <div className="mt-[28px] flex min-w-0 flex-col gap-5">
        {toast && (
          <div
            className="rounded-[10px] px-4 py-3 text-[14px] font-medium"
            style={{ background: "var(--green-tint)", border: "1px solid var(--green)", color: "var(--ink)" }}
            role="status"
            aria-live="polite"
          >
            {toast}
          </div>
        )}
        {error && (
          <div
            className="rounded-[10px] px-4 py-3 text-[14px]"
            style={{ background: "var(--red-tint)", border: "1px solid var(--red)", color: "var(--ink)" }}
            role="alert"
          >
            {error}
          </div>
        )}

        <div className="flex min-w-0 flex-col gap-3 sm:flex-row sm:flex-wrap">
          <MetricCard value={stats ? String(stats.total_pending) : "—"} label="Total pending" />
          <MetricCard value={stats ? String(stats.under_review) : "—"} label="Under review" />
          <MetricCard value={stats ? String(stats.approved_cases) : "—"} label="Approved" />
          <MetricCard value={stats ? String(stats.corrected_cases) : "—"} label="Corrected" />
          <MetricCard value={stats ? String(stats.rejected_cases) : "—"} label="Rejected" />
        </div>

        <div className="flex min-w-0 flex-wrap gap-2" role="tablist" aria-label="Queue tabs">
          {tabs.map((t, i) => (
            <button
              key={t.k}
              ref={(el) => {
                tabRefs.current[i] = el;
              }}
              role="tab"
              id={`tab-${t.k}`}
              aria-selected={tab === t.k}
              aria-controls={`panel-${t.k}`}
              tabIndex={tab === t.k ? 0 : -1}
              onClick={() => {
                setTab(t.k);
                setPage(1);
              }}
              onKeyDown={(e) => onTabKeyDown(e, i)}
              className="rounded-[10px] px-4 text-[14px] font-semibold"
              style={{
                background: tab === t.k ? "var(--ink)" : "#fff",
                color: tab === t.k ? "#fff" : "var(--ink)",
                border: "1px solid var(--line)",
                minHeight: 44,
              }}
            >
              {t.label}
            </button>
          ))}
        </div>

        {(tab === "waiting" || tab === "resolved") && (
          <div
            className="flex flex-col gap-3 bg-white p-4 sm:flex-row sm:items-center sm:justify-between"
            style={{ border: "1px solid var(--line)", borderRadius: 14 }}
          >
            <div className="flex flex-wrap items-center gap-2">
              {tab === "waiting" && (
                <select
                  aria-label="Filter queue status"
                  value={statusFilter}
                  onChange={(e) => {
                    setStatusFilter(e.target.value);
                    setPage(1);
                  }}
                  className="rounded-[10px] px-3 text-[14px]"
                  style={{ border: "1px solid var(--line)", background: "var(--paper)", minHeight: 42 }}
                >
                  <option value="open">All open (Pending + Under Review)</option>
                  <option value="pending">Pending only</option>
                  <option value="under_review">Under Review only</option>
                </select>
              )}
              <select
                aria-label="Filter subject"
                value={subjectFilter}
                onChange={(e) => {
                  setSubjectFilter(e.target.value);
                  setPage(1);
                }}
                className="rounded-[10px] px-3 text-[14px]"
                style={{ border: "1px solid var(--line)", background: "var(--paper)", minHeight: 42 }}
              >
                <option value="all">All subjects</option>
                {SUBJECTS.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
            </div>
            <div className="relative min-w-[240px]">
              <Search
                size={15}
                className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2"
                style={{ color: "var(--muted)" }}
                aria-hidden="true"
              />
              <input
                type="text"
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setPage(1);
                }}
                placeholder="Search question, case ID, or user..."
                aria-label="Search review queue"
                className="w-full rounded-[10px] pl-9 pr-3 text-[14px]"
                style={{ border: "1px solid var(--line)", background: "var(--paper)", minHeight: 42 }}
              />
            </div>
          </div>
        )}

        {tab === "waiting" && (
          <div
            id="panel-waiting"
            role="tabpanel"
            aria-labelledby="tab-waiting"
            className="flex min-w-0 flex-col gap-4"
            tabIndex={0}
          >
            {pagedCases.length === 0 ? (
              <div className="min-w-0 bg-white p-8 text-center" style={{ border: "1px solid var(--line)", borderRadius: 14 }}>
                <p className="text-[16px]" style={{ color: "var(--ink)" }}>
                  The queue is empty for the current filter. New escalated questions will appear here.
                </p>
              </div>
            ) : (
              pagedCases.map((c) => (
                <ReviewCaseCard
                  key={c.id}
                  c={c}
                  reviewer={reviewer}
                  onAction={handleCardAction}
                  onClaim={handleClaim}
                  onRelease={handleRelease}
                />
              ))
            )}
          </div>
        )}

        {tab === "resolved" && (
          <div
            id="panel-resolved"
            role="tabpanel"
            aria-labelledby="tab-resolved"
            className="table-scroll min-w-0 bg-white"
            style={{ border: "1px solid var(--line)", borderRadius: 14 }}
            tabIndex={0}
            aria-label="Resolved cases table. Scroll horizontally to see all columns."
          >
            {pagedCases.length === 0 ? (
              <p className="p-6 text-[15px]" style={{ color: "var(--muted)" }}>
                No resolved cases match this filter yet.
              </p>
            ) : (
              <table className="w-full min-w-[920px] text-left text-[14px]">
                <thead>
                  <tr style={{ borderBottom: "1px solid var(--line)", color: "var(--muted)" }}>
                    <th className="px-4 py-3 font-medium" scope="col">Id</th>
                    <th className="px-4 py-3 font-medium" scope="col">Question</th>
                    <th className="px-4 py-3 font-medium" scope="col">AI draft</th>
                    <th className="px-4 py-3 font-medium" scope="col">Decision</th>
                    <th className="px-4 py-3 font-medium" scope="col">Final answer</th>
                    <th className="px-4 py-3 font-medium" scope="col">Reviewer</th>
                    <th className="px-4 py-3 font-medium" scope="col">Note / Reason</th>
                    <th className="px-4 py-3 font-medium" scope="col">Time</th>
                  </tr>
                </thead>
                <tbody>
                  {pagedCases.map((c) => (
                    <tr key={c.id} style={{ borderBottom: "1px solid #EAF0F4" }}>
                      <td className="px-4 py-3 tabular-nums">{c.id}</td>
                      <td className="max-w-[240px] px-4 py-3" style={{ overflowWrap: "break-word" }}>{c.question}</td>
                      <td className="max-w-[200px] px-4 py-3" style={{ color: "var(--muted)", overflowWrap: "break-word" }}>
                        {c.tier2_answer ?? c.tier1_answer ?? "—"}
                      </td>
                      <td className="px-4 py-3 font-medium">
                        {c.review?.decision === "approve"
                          ? "Approved"
                          : c.review?.decision === "edit"
                            ? "Corrected"
                            : "Rejected"}
                      </td>
                      <td className="max-w-[200px] px-4 py-3" style={{ overflowWrap: "break-word" }}>{c.final_answer ?? "—"}</td>
                      <td className="px-4 py-3">{c.review?.reviewer}</td>
                      <td className="max-w-[180px] px-4 py-3" style={{ color: "var(--muted)", overflowWrap: "break-word" }}>
                        {c.review?.rejection_reason || c.review?.note || "—"}
                      </td>
                      <td className="whitespace-nowrap px-4 py-3" style={{ color: "var(--muted)" }}>
                        {new Date(c.review?.ts ?? c.ts).toLocaleString()}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        )}

        {(tab === "waiting" || tab === "resolved") && totalPages > 1 && (
          <div className="flex items-center justify-between bg-white px-4 py-3" style={{ border: "1px solid var(--line)", borderRadius: 12 }}>
            <span className="text-[13px]" style={{ color: "var(--muted)" }}>
              Page {page} of {totalPages} ({totalCases} cases)
            </span>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="inline-flex items-center gap-1 rounded-[8px] px-3 text-[13px] font-semibold disabled:opacity-40"
                style={{ border: "1px solid var(--line)", minHeight: 36 }}
              >
                <ChevronLeft size={15} /> Prev
              </button>
              <button
                type="button"
                disabled={page >= totalPages}
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                className="inline-flex items-center gap-1 rounded-[8px] px-3 text-[13px] font-semibold disabled:opacity-40"
                style={{ border: "1px solid var(--line)", minHeight: 36 }}
              >
                Next <ChevronRight size={15} />
              </button>
            </div>
          </div>
        )}

        {tab === "history" && (
          <div id="panel-history" role="tabpanel" aria-labelledby="tab-history" className="flex flex-col gap-4" tabIndex={0}>
            <div className="flex flex-wrap items-center justify-between gap-3 bg-white p-4" style={{ border: "1px solid var(--line)", borderRadius: 14 }}>
              <label className="inline-flex items-center gap-2 text-[14px] font-medium" style={{ color: "var(--ink)" }}>
                <input
                  type="checkbox"
                  checked={mineOnly}
                  onChange={(e) => {
                    setMineOnly(e.target.checked);
                    setHistoryPage(1);
                  }}
                />
                Show only my review decisions
              </label>
              {historyTotalPages > 1 && (
                <div className="flex items-center gap-2 text-[13px]">
                  <button
                    type="button"
                    disabled={historyPage <= 1}
                    onClick={() => setHistoryPage((p) => Math.max(1, p - 1))}
                    className="rounded-[8px] px-2.5 disabled:opacity-40"
                    style={{ border: "1px solid var(--line)", minHeight: 34 }}
                  >
                    Prev
                  </button>
                  <span>Page {historyPage} / {historyTotalPages}</span>
                  <button
                    type="button"
                    disabled={historyPage >= historyTotalPages}
                    onClick={() => setHistoryPage((p) => Math.min(historyTotalPages, p + 1))}
                    className="rounded-[8px] px-2.5 disabled:opacity-40"
                    style={{ border: "1px solid var(--line)", minHeight: 34 }}
                  >
                    Next
                  </button>
                </div>
              )}
            </div>
            <div className="table-scroll bg-white" style={{ border: "1px solid var(--line)", borderRadius: 14 }}>
              {historyItems.length === 0 ? (
                <p className="p-6 text-[15px]" style={{ color: "var(--muted)" }}>
                  No review history found.
                </p>
              ) : (
                <table className="w-full min-w-[820px] text-left text-[14px]">
                  <thead>
                    <tr style={{ borderBottom: "1px solid var(--line)", color: "var(--muted)" }}>
                      <th className="px-4 py-3 font-medium">Case</th>
                      <th className="px-4 py-3 font-medium">Question</th>
                      <th className="px-4 py-3 font-medium">Decision</th>
                      <th className="px-4 py-3 font-medium">Reviewer</th>
                      <th className="px-4 py-3 font-medium">Notes / Rejection Reason</th>
                      <th className="px-4 py-3 font-medium">Reviewed At</th>
                    </tr>
                  </thead>
                  <tbody>
                    {historyItems.map((h) => (
                      <tr key={h.review_id} style={{ borderBottom: "1px solid #EAF0F4" }}>
                        <td className="px-4 py-3 tabular-nums font-medium">#{h.case_id}</td>
                        <td className="max-w-[260px] px-4 py-3" style={{ overflowWrap: "break-word" }}>{h.question}</td>
                        <td className="px-4 py-3 font-semibold">
                          {h.decision === "approve" ? "Approved" : h.decision === "edit" ? "Corrected" : "Rejected"}
                        </td>
                        <td className="px-4 py-3">{h.reviewer_name}</td>
                        <td className="max-w-[220px] px-4 py-3" style={{ color: "var(--muted)", overflowWrap: "break-word" }}>
                          {h.rejection_reason || h.note || "—"}
                        </td>
                        <td className="whitespace-nowrap px-4 py-3" style={{ color: "var(--muted)" }}>
                          {new Date(h.reviewed_at).toLocaleString()}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          </div>
        )}

        {tab === "log" && (
          <div id="panel-log" role="tabpanel" aria-labelledby="tab-log" className="flex min-w-0 flex-col gap-4" tabIndex={0}>
            <div className="flex min-w-0 flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <p className="min-w-0 text-[14px]" style={{ color: "var(--muted)" }}>
                Edits and rejections recorded for auditability. Reviewer edits are not auto-trained without curation.
              </p>
              <button
                onClick={downloadCorrections}
                disabled={corrections.length === 0}
                className="inline-flex shrink-0 items-center justify-center gap-2 rounded-[10px] px-4 text-[14px] font-semibold disabled:opacity-50"
                style={{ background: "var(--ink)", color: "#fff", minHeight: 44 }}
              >
                <Download size={16} aria-hidden="true" focusable="false" />
                Download corrections (CSV)
              </button>
            </div>
            <div
              className="table-scroll min-w-0 bg-white"
              style={{ border: "1px solid var(--line)", borderRadius: 14 }}
              tabIndex={0}
              aria-label="Corrections log table. Scroll horizontally to see all columns."
            >
              {corrections.length === 0 ? (
                <p className="p-6 text-[15px]" style={{ color: "var(--muted)" }}>
                  No corrections yet.
                </p>
              ) : (
                <table className="w-full min-w-[800px] text-left text-[14px]">
                  <thead>
                    <tr style={{ borderBottom: "1px solid var(--line)", color: "var(--muted)" }}>
                      <th className="px-4 py-3 font-medium" scope="col">Id</th>
                      <th className="px-4 py-3 font-medium" scope="col">Question</th>
                      <th className="px-4 py-3 font-medium" scope="col">AI draft</th>
                      <th className="px-4 py-3 font-medium" scope="col">Decision</th>
                      <th className="px-4 py-3 font-medium" scope="col">Final answer</th>
                      <th className="px-4 py-3 font-medium" scope="col">Reviewer</th>
                    </tr>
                  </thead>
                  <tbody>
                    {corrections.map((c) => (
                      <tr key={c.id} style={{ borderBottom: "1px solid #EAF0F4" }}>
                        <td className="px-4 py-3">{c.id}</td>
                        <td className="max-w-[260px] px-4 py-3" style={{ overflowWrap: "break-word" }}>{c.question}</td>
                        <td className="max-w-[200px] px-4 py-3" style={{ color: "var(--muted)", overflowWrap: "break-word" }}>
                          {c.tier2_answer ?? c.tier1_answer ?? "—"}
                        </td>
                        <td className="px-4 py-3">{c.review?.decision === "edit" ? "Corrected" : "Rejected"}</td>
                        <td className="max-w-[220px] px-4 py-3" style={{ overflowWrap: "break-word" }}>{c.final_answer ?? "—"}</td>
                        <td className="px-4 py-3">{c.review?.reviewer}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
