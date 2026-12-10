import { useCallback, useEffect, useState } from "react";
import { ChevronLeft, ChevronRight, RefreshCw, Search } from "lucide-react";
import type { AuditLogItem } from "../types";
import { api, ApiError } from "../lib/api";

export default function AdminAuditLogsPage() {
  const [items, setItems] = useState<AuditLogItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [actionFilter, setActionFilter] = useState("");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setError(null);
    setLoading(true);
    try {
      const res = await api.adminAuditLogs({
        action: actionFilter.trim() || undefined,
        search: search.trim() || undefined,
        page,
        page_size: 25,
      });
      setItems(res.items);
      setTotal(res.total);
      setTotalPages(res.total_pages);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load audit logs.");
    } finally {
      setLoading(false);
    }
  }, [actionFilter, search, page]);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div className="mx-auto w-full min-w-0" style={{ maxWidth: 1180 }}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="font-serif-display page-title">Admin · Audit Logs</h1>
          <p className="mt-2 max-w-[66ch] text-[16px]" style={{ color: "var(--muted)" }}>
            Immutable audit trail of authentication events, medical QA routing, human review decisions, and administrative actions.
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
        {error && (
          <div
            className="rounded-[10px] px-4 py-3 text-[14px]"
            style={{ background: "var(--red-tint)", border: "1px solid var(--red)", color: "var(--ink)" }}
            role="alert"
          >
            {error}
          </div>
        )}

        <div
          className="flex flex-col gap-3 bg-white p-4 sm:flex-row sm:items-center"
          style={{ border: "1px solid var(--line)", borderRadius: 14 }}
        >
          <div className="relative flex-1">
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
              placeholder="Search actor email, action, entity ID, or metadata..."
              aria-label="Search audit logs"
              className="w-full rounded-[10px] pl-9 pr-3 text-[14px]"
              style={{ border: "1px solid var(--line)", background: "var(--paper)", minHeight: 42 }}
            />
          </div>
          <select
            aria-label="Filter action prefix"
            value={actionFilter}
            onChange={(e) => {
              setActionFilter(e.target.value);
              setPage(1);
            }}
            className="rounded-[10px] px-3 text-[14px]"
            style={{ border: "1px solid var(--line)", background: "var(--paper)", minHeight: 42 }}
          >
            <option value="">All actions</option>
            <option value="auth.">Authentication (auth.*)</option>
            <option value="case.">QA Inference (case.*)</option>
            <option value="review.">Human Review (review.*)</option>
            <option value="admin.">Admin Actions (admin.*)</option>
            <option value="settings.">Settings (settings.*)</option>
          </select>
        </div>

        <div className="table-scroll bg-white" style={{ border: "1px solid var(--line)", borderRadius: 14 }}>
          {items.length === 0 ? (
            <p className="p-6 text-[15px]" style={{ color: "var(--muted)" }}>
              No audit log entries match your filters.
            </p>
          ) : (
            <table className="w-full min-w-[920px] text-left text-[13px]">
              <thead>
                <tr style={{ borderBottom: "1px solid var(--line)", color: "var(--muted)" }}>
                  <th className="px-4 py-3 font-medium">Timestamp</th>
                  <th className="px-4 py-3 font-medium">Actor</th>
                  <th className="px-4 py-3 font-medium">Action</th>
                  <th className="px-4 py-3 font-medium">Entity ID</th>
                  <th className="px-4 py-3 font-medium">Metadata</th>
                </tr>
              </thead>
              <tbody>
                {items.map((log) => (
                  <tr key={log.id} style={{ borderBottom: "1px solid #EAF0F4" }}>
                    <td className="whitespace-nowrap px-4 py-2.5" style={{ color: "var(--muted)" }}>
                      {new Date(log.timestamp).toLocaleString()}
                    </td>
                    <td className="px-4 py-2.5">
                      {log.actor_email ? (
                        <div>
                          <span className="font-medium" style={{ color: "var(--ink)" }}>{log.actor_email}</span>{" "}
                          <span className="text-[11px]" style={{ color: "var(--muted)" }}>({log.actor_role})</span>
                        </div>
                      ) : (
                        <span style={{ color: "var(--muted)" }}>System / Anonymous</span>
                      )}
                    </td>
                    <td className="px-4 py-2.5">
                      <code className="rounded px-1.5 py-0.5 text-[12px]" style={{ background: "var(--paper)" }}>
                        {log.action}
                      </code>
                    </td>
                    <td className="px-4 py-2.5 tabular-nums">{log.entity_id ?? "—"}</td>
                    <td className="max-w-[320px] px-4 py-2.5" style={{ color: "var(--muted)", overflowWrap: "break-word" }}>
                      {log.metadata ? JSON.stringify(log.metadata) : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>

        {totalPages > 1 && (
          <div className="flex items-center justify-between bg-white px-4 py-3" style={{ border: "1px solid var(--line)", borderRadius: 12 }}>
            <span className="text-[13px]" style={{ color: "var(--muted)" }}>
              Page {page} of {totalPages} ({total} audit records)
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
    </div>
  );
}
