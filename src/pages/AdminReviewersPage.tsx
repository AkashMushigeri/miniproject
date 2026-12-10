import { useCallback, useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import type { AdminReviewersResponse } from "../types";
import { api, ApiError } from "../lib/api";
import MetricCard from "../components/MetricCard";

export default function AdminReviewersPage({
  onOpenQueue,
}: {
  onOpenQueue?: () => void;
}) {
  const [data, setData] = useState<AdminReviewersResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setError(null);
    setLoading(true);
    try {
      const res = await api.adminReviewers();
      setData(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load reviewer metrics.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div className="mx-auto w-full min-w-0" style={{ maxWidth: 1180 }}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="font-serif-display page-title">Admin · Reviewer Management</h1>
          <p className="mt-2 max-w-[66ch] text-[16px]" style={{ color: "var(--muted)" }}>
            Monitor clinical reviewers, active case claims, pending backlog, completed reviews, and turnaround performance.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={load}
            className="inline-flex items-center gap-2 rounded-[10px] px-3.5 text-[14px] font-semibold"
            style={{ background: "#fff", color: "var(--ink)", border: "1px solid var(--line)", minHeight: 44 }}
          >
            <RefreshCw size={15} className={loading ? "animate-spin" : ""} aria-hidden="true" />
            Refresh
          </button>
          {onOpenQueue && (
            <button
              type="button"
              onClick={onOpenQueue}
              className="rounded-[10px] px-4 text-[14px] font-semibold"
              style={{ background: "var(--teal)", color: "#fff", minHeight: 44 }}
            >
              Inspect Review Queue
            </button>
          )}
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

      {data && (
        <div className="mt-[26px] flex flex-col gap-6">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
            <MetricCard value={String(data.summary.total_reviewers)} label="Dedicated reviewers" />
            <MetricCard value={String(data.summary.active_reviewers)} label="Active reviewers" />
            <MetricCard value={String(data.summary.pending_unclaimed)} label="Unclaimed pending" />
            <MetricCard value={String(data.summary.under_review)} label="Currently under review" />
            <MetricCard value={String(data.summary.total_completed)} label="Completed reviews" />
          </div>

          <section className="table-scroll bg-white p-5" style={{ border: "1px solid var(--line)", borderRadius: 14 }}>
            <h2 className="font-serif-display section-title">Reviewer Workload &amp; Performance</h2>
            <p className="mt-1 text-[14px]" style={{ color: "var(--muted)" }}>
              Includes accounts with REVIEWER or ADMIN permissions.
            </p>
            {data.reviewers.length === 0 ? (
              <p className="mt-4 text-[14px]" style={{ color: "var(--muted)" }}>
                No reviewer accounts found.
              </p>
            ) : (
              <table className="mt-4 w-full min-w-[920px] text-left text-[14px]">
                <thead>
                  <tr style={{ borderBottom: "1px solid var(--line)", color: "var(--muted)" }}>
                    <th className="py-2.5 pr-4 font-medium">Reviewer</th>
                    <th className="py-2.5 pr-4 font-medium">Role / Status</th>
                    <th className="py-2.5 pr-4 font-medium">In Progress</th>
                    <th className="py-2.5 pr-4 font-medium">Completed</th>
                    <th className="py-2.5 pr-4 font-medium">Approved</th>
                    <th className="py-2.5 pr-4 font-medium">Corrected</th>
                    <th className="py-2.5 pr-4 font-medium">Rejected</th>
                    <th className="py-2.5 pr-4 font-medium">Avg Turnaround</th>
                    <th className="py-2.5 font-medium">Last Review</th>
                  </tr>
                </thead>
                <tbody>
                  {data.reviewers.map((r) => (
                    <tr key={r.id} style={{ borderBottom: "1px solid #EAF0F4" }}>
                      <td className="py-3 pr-4">
                        <div className="font-semibold" style={{ color: "var(--ink)" }}>{r.name}</div>
                        <div className="text-[12px]" style={{ color: "var(--muted)" }}>{r.email}</div>
                      </td>
                      <td className="py-3 pr-4">
                        <span className="mr-1.5 font-medium">{r.role}</span>
                        <span
                          className="rounded-full px-2 py-0.5 text-[11px] font-semibold"
                          style={{
                            background: r.is_active ? "var(--green-tint)" : "var(--red-tint)",
                            color: r.is_active ? "#145339" : "#8D251F",
                          }}
                        >
                          {r.is_active ? "Active" : "Inactive"}
                        </span>
                      </td>
                      <td className="py-3 pr-4 tabular-nums">{r.currently_under_review}</td>
                      <td className="py-3 pr-4 tabular-nums font-semibold">{r.total_reviewed}</td>
                      <td className="py-3 pr-4 tabular-nums">{r.approved}</td>
                      <td className="py-3 pr-4 tabular-nums">{r.corrected}</td>
                      <td className="py-3 pr-4 tabular-nums">{r.rejected}</td>
                      <td className="py-3 pr-4 tabular-nums">
                        {r.avg_turnaround_minutes !== null && r.avg_turnaround_minutes !== undefined
                          ? `${r.avg_turnaround_minutes} min`
                          : "—"}
                      </td>
                      <td className="whitespace-nowrap py-3 text-[13px]" style={{ color: "var(--muted)" }}>
                        {r.last_reviewed_at ? new Date(r.last_reviewed_at).toLocaleString() : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
