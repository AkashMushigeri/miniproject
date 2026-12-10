import { useCallback, useEffect, useState } from "react";
import { ChevronLeft, ChevronRight, Eye, RefreshCw, Search, UserCheck, X } from "lucide-react";
import type { Case, ReviewerStatsItem } from "../types";
import { SUBJECTS, api, ApiError } from "../lib/api";

export default function AdminQueriesPage() {
  const [cases, setCases] = useState<Case[]>([]);
  const [reviewers, setReviewers] = useState<ReviewerStatsItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [routeFilter, setRouteFilter] = useState("all");
  const [statusFilter, setStatusFilter] = useState("all");
  const [subjectFilter, setSubjectFilter] = useState("all");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const [selectedCase, setSelectedCase] = useState<Case | null>(null);
  const [assignTarget, setAssignTarget] = useState<Record<number, number>>({});
  const [assigningId, setAssigningId] = useState<number | null>(null);

  const load = useCallback(async () => {
    setError(null);
    setLoading(true);
    try {
      const [res, revRes] = await Promise.all([
        api.adminCases({
          route: routeFilter,
          status: statusFilter,
          subject: subjectFilter,
          search: search.trim() || undefined,
          page,
          page_size: 12,
        }),
        api.adminReviewers(),
      ]);
      setCases(res.items);
      setTotal(res.total);
      setTotalPages(res.total_pages);
      const activeStaff = revRes.reviewers.filter((r) => r.is_active);
      setReviewers(activeStaff);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load queries.");
    } finally {
      setLoading(false);
    }
  }, [routeFilter, statusFilter, subjectFilter, search, page]);

  useEffect(() => {
    load();
  }, [load]);

  const handleAssign = async (caseId: number) => {
    const chosenId = assignTarget[caseId] || reviewers[0]?.id;
    if (!chosenId) {
      setError("No active reviewer available to assign.");
      return;
    }
    setError(null);
    setToast(null);
    setAssigningId(caseId);
    try {
      const updated = await api.adminAssignCase(caseId, chosenId, "Assigned via Admin Query Management");
      setToast(`Case #${caseId} assigned to ${updated.claimed_by || "reviewer"}.`);
      await load();
      if (selectedCase?.id === caseId) {
        setSelectedCase(updated);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to assign case.");
    } finally {
      setAssigningId(null);
    }
  };

  return (
    <div className="mx-auto w-full min-w-0" style={{ maxWidth: 1180 }}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="font-serif-display page-title">Admin · Query &amp; Review Management</h1>
          <p className="mt-2 max-w-[66ch] text-[16px]" style={{ color: "var(--muted)" }}>
            Inspect all chatbot queries, view review decisions and comments, and assign or reassign queries to active reviewers.
          </p>
        </div>
        <button
          type="button"
          onClick={load}
          className="inline-flex items-center gap-2 rounded-[10px] px-3.5 text-[14px] font-semibold"
          style={{ background: "#fff", color: "var(--ink)", border: "1px solid var(--line)", minHeight: 44 }}
        >
          <RefreshCw size={15} className={loading ? "animate-spin" : ""} aria-hidden="true" />
          Refresh
        </button>
      </div>

      <div className="mt-[26px] flex flex-col gap-4">
        {toast && (
          <div
            className="rounded-[10px] px-4 py-3 text-[14px] font-medium"
            style={{ background: "var(--green-tint)", border: "1px solid var(--green)", color: "var(--ink)" }}
            role="status"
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

        {/* Filters */}
        <div
          className="flex flex-col gap-3 bg-white p-4 sm:flex-row sm:flex-wrap sm:items-center sm:justify-between"
          style={{ border: "1px solid var(--line)", borderRadius: 14 }}
        >
          <div className="relative min-w-[220px] flex-1">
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
              placeholder="Search question, user email, case ID, or reviewer..."
              aria-label="Search queries"
              className="w-full rounded-[10px] pl-9 pr-3 text-[14px]"
              style={{ border: "1px solid var(--line)", background: "var(--paper)", minHeight: 42 }}
            />
          </div>
          <div className="flex flex-wrap gap-2">
            <select
              aria-label="Filter by route"
              value={routeFilter}
              onChange={(e) => {
                setRouteFilter(e.target.value);
                setPage(1);
              }}
              className="rounded-[10px] px-3 text-[14px]"
              style={{ border: "1px solid var(--line)", background: "var(--paper)", minHeight: 42 }}
            >
              <option value="all">All routes</option>
              <option value="direct">Tier 1 Direct</option>
              <option value="tier2">Tier 2 Verified</option>
              <option value="human">Tier 3 Human</option>
            </select>
            <select
              aria-label="Filter by status"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setPage(1);
              }}
              className="rounded-[10px] px-3 text-[14px]"
              style={{ border: "1px solid var(--line)", background: "var(--paper)", minHeight: 42 }}
            >
              <option value="all">All statuses</option>
              <option value="open">Open (Pending + Under Review)</option>
              <option value="pending">Pending</option>
              <option value="under_review">Under Review</option>
              <option value="resolved">Resolved</option>
              <option value="answered">Answered</option>
            </select>
            <select
              aria-label="Filter by subject"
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
        </div>

        {/* Table */}
        <div className="table-scroll bg-white" style={{ border: "1px solid var(--line)", borderRadius: 14 }}>
          {loading && cases.length === 0 ? (
            <p className="p-6 text-[15px]" style={{ color: "var(--muted)" }}>
              Loading chatbot queries…
            </p>
          ) : cases.length === 0 ? (
            <p className="p-6 text-[15px]" style={{ color: "var(--muted)" }}>
              No queries matched your filters.
            </p>
          ) : (
            <table className="w-full min-w-[1040px] text-left text-[13px]">
              <thead>
                <tr style={{ borderBottom: "1px solid var(--line)", color: "var(--muted)" }}>
                  <th className="px-4 py-3 font-medium">Case</th>
                  <th className="px-4 py-3 font-medium">Submitted By</th>
                  <th className="px-4 py-3 font-medium">Question</th>
                  <th className="px-4 py-3 font-medium">Route / Score</th>
                  <th className="px-4 py-3 font-medium">Status / Review</th>
                  <th className="px-4 py-3 font-medium">Assign Reviewer</th>
                  <th className="px-4 py-3 font-medium">Details</th>
                </tr>
              </thead>
              <tbody>
                {cases.map((c) => {
                  const canAssign = c.status !== "resolved";
                  const selectedRev = assignTarget[c.id] || reviewers[0]?.id || 0;
                  return (
                    <tr key={c.id} style={{ borderBottom: "1px solid #EAF0F4" }}>
                      <td className="px-4 py-3 tabular-nums font-semibold">
                        #{c.id}
                        <div className="text-[11px] font-normal" style={{ color: "var(--muted)" }}>
                          {c.subject}
                        </div>
                      </td>
                      <td className="px-4 py-3">
                        <div className="font-medium" style={{ color: "var(--ink)" }}>
                          {c.submitted_by_name || `User #${c.user_id}`}
                        </div>
                        <div className="text-[11px]" style={{ color: "var(--muted)" }}>
                          {c.submitted_by_email || ""}
                        </div>
                      </td>
                      <td className="max-w-[260px] px-4 py-3" style={{ overflowWrap: "break-word" }}>
                        {c.question}
                      </td>
                      <td className="px-4 py-3">
                        <div className="font-semibold uppercase">{c.route}</div>
                        <div className="text-[12px]" style={{ color: "var(--muted)" }}>
                          {c.score.toFixed(2)} ({c.band})
                        </div>
                      </td>
                      <td className="px-4 py-3">
                        <div className="font-semibold">{c.status}</div>
                        {c.claimed_by && !c.review && (
                          <div className="text-[11px]" style={{ color: "var(--muted)" }}>
                            Assigned: {c.claimed_by}
                          </div>
                        )}
                        {c.review && (
                          <div className="text-[11px]" style={{ color: "var(--muted)" }}>
                            {c.review.decision} by {c.review.reviewer}
                          </div>
                        )}
                      </td>
                      <td className="px-4 py-3">
                        {canAssign ? (
                          <div className="flex items-center gap-1.5">
                            <select
                              aria-label={`Assign reviewer for case ${c.id}`}
                              value={selectedRev}
                              onChange={(e) =>
                                setAssignTarget((prev) => ({ ...prev, [c.id]: Number(e.target.value) }))
                              }
                              className="max-w-[160px] rounded-[8px] px-2 text-[12px]"
                              style={{ border: "1px solid var(--line)", background: "var(--paper)", minHeight: 34 }}
                            >
                              {reviewers.map((r) => (
                                <option key={r.id} value={r.id}>
                                  {r.name} ({r.role})
                                </option>
                              ))}
                            </select>
                            <button
                              type="button"
                              disabled={assigningId === c.id || reviewers.length === 0}
                              onClick={() => handleAssign(c.id)}
                              className="inline-flex items-center gap-1 rounded-[8px] px-2.5 text-[12px] font-semibold disabled:opacity-50"
                              style={{ background: "var(--teal)", color: "#fff", minHeight: 34 }}
                            >
                              <UserCheck size={13} />
                              {c.claimed_by ? "Reassign" : "Assign"}
                            </button>
                          </div>
                        ) : (
                          <span className="text-[12px]" style={{ color: "var(--muted)" }}>
                            Completed
                          </span>
                        )}
                      </td>
                      <td className="px-4 py-3">
                        <button
                          type="button"
                          onClick={() => setSelectedCase(c)}
                          className="inline-flex items-center gap-1 rounded-[8px] px-2.5 text-[12px] font-semibold"
                          style={{ border: "1px solid var(--line)", minHeight: 34 }}
                        >
                          <Eye size={13} /> Inspect
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </div>

        {totalPages > 1 && (
          <div className="flex items-center justify-between bg-white px-4 py-3" style={{ border: "1px solid var(--line)", borderRadius: 12 }}>
            <span className="text-[13px]" style={{ color: "var(--muted)" }}>
              Page {page} of {totalPages} ({total} total queries)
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
      </div>

      {selectedCase && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto p-4"
          style={{ background: "rgba(15, 42, 61, 0.58)" }}
          role="dialog"
          aria-modal="true"
        >
          <div className="my-auto max-h-[90vh] w-full max-w-[760px] overflow-y-auto bg-white p-6" style={{ borderRadius: 16, border: "1px solid var(--line)" }}>
            <div className="flex items-start justify-between gap-2">
              <div>
                <h2 className="font-serif-display text-[22px]" style={{ color: "var(--ink)" }}>
                  Query #{selectedCase.id} Details
                </h2>
                <p className="text-[13px]" style={{ color: "var(--muted)" }}>
                  Submitted {new Date(selectedCase.ts).toLocaleString()} by {selectedCase.submitted_by_email || `User #${selectedCase.user_id}`}
                </p>
              </div>
              <button type="button" onClick={() => setSelectedCase(null)} aria-label="Close" style={{ minHeight: 36, minWidth: 36 }}>
                <X size={18} />
              </button>
            </div>

            <div className="mt-4 space-y-3 text-[14px]">
              <div className="rounded-[10px] p-3.5" style={{ background: "var(--paper)", border: "1px solid var(--line)" }}>
                <div className="text-[12px] font-semibold uppercase" style={{ color: "var(--muted)" }}>Question ({selectedCase.subject})</div>
                <div className="mt-1 font-medium" style={{ color: "var(--ink)" }}>{selectedCase.question}</div>
              </div>
              <div className="rounded-[10px] p-3.5" style={{ background: "var(--paper)", border: "1px solid var(--line)" }}>
                <div className="text-[12px] font-semibold uppercase" style={{ color: "var(--muted)" }}>Original Chatbot Draft</div>
                <div className="mt-1 whitespace-pre-wrap" style={{ color: "var(--ink)" }}>
                  {selectedCase.tier2_answer ?? selectedCase.tier1_answer ?? "No draft generated"}
                </div>
              </div>
              {selectedCase.final_answer && (
                <div className="rounded-[10px] p-3.5" style={{ background: "var(--green-tint)", border: "1px solid var(--green)" }}>
                  <div className="text-[12px] font-semibold uppercase" style={{ color: "#145339" }}>Final Released Answer</div>
                  <div className="mt-1 whitespace-pre-wrap" style={{ color: "var(--ink)" }}>{selectedCase.final_answer}</div>
                </div>
              )}
              <div className="rounded-[10px] p-3.5" style={{ background: "#fff", border: "1px solid var(--line)" }}>
                <div><strong>Route:</strong> {selectedCase.route} ({selectedCase.band}, score {selectedCase.score.toFixed(2)})</div>
                <div><strong>Status:</strong> {selectedCase.status}</div>
                <div><strong>Routing Reason:</strong> {selectedCase.reason}</div>
                {selectedCase.claimed_by && <div><strong>Assigned Reviewer:</strong> {selectedCase.claimed_by}</div>}
                {selectedCase.assigned_by && <div><strong>Assigned By Admin:</strong> {selectedCase.assigned_by}</div>}
                {selectedCase.review && (
                  <div className="mt-2 border-t pt-2" style={{ borderColor: "#EAF0F4" }}>
                    <div><strong>Review Decision:</strong> {selectedCase.review.decision} by {selectedCase.review.reviewer}</div>
                    {selectedCase.review.note && <div><strong>Reviewer Comment:</strong> {selectedCase.review.note}</div>}
                    {selectedCase.review.rejection_reason && <div><strong>Rejection Reason:</strong> {selectedCase.review.rejection_reason}</div>}
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
