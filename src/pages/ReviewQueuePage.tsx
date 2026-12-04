import { useRef, useState } from "react";
import { Download } from "lucide-react";
import type { Case } from "../types";
import MetricCard from "../components/MetricCard";
import ReviewCaseCard from "./ReviewCaseCard";
import { downloadSafeCSV } from "../lib/api";

type TabKey = "waiting" | "resolved" | "log";

export default function ReviewQueuePage({
  cases,
  reviewer,
  onReview,
}: {
  cases: Case[];
  reviewer: string;
  onReview: (id: number, d: "approve" | "edit" | "reject", edited: string | null, note: string) => Promise<void>;
}) {
  const [tab, setTab] = useState<TabKey>("waiting");
  const [toast, setToast] = useState<string | null>(null);
  const tabRefs = useRef<(HTMLButtonElement | null)[]>([]);

  const handleCardAction = async (
    id: number,
    d: "approve" | "edit" | "reject",
    edited: string | null,
    note: string
  ) => {
    await onReview(id, d, edited, note);
    setToast(`Case ${id} ${d === "approve" ? "approved" : d === "edit" ? "corrected" : "rejected"} — saved to database.`);
  };

  const waiting = cases.filter((c) => c.status === "pending").sort((a, b) => a.score - b.score);
  const resolved = cases.filter((c) => c.status === "resolved").sort((a, b) => +new Date(b.ts) - +new Date(a.ts));
  const corrections = resolved.filter((c) => c.review && (c.review.decision === "edit" || c.review.decision === "reject"));

  const tabs: { k: TabKey; label: string }[] = [
    { k: "waiting", label: `Waiting (${waiting.length})` },
    { k: "resolved", label: `Resolved (${resolved.length})` },
    { k: "log", label: "Corrections log" },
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
        reviewer: c.review?.reviewer ?? "",
        note: c.review?.note ?? "",
        ts: c.review?.ts ?? c.ts,
      }))
    );
  };

  return (
    <div className="mx-auto w-full min-w-0" style={{ maxWidth: 1180 }}>
      <h1 className="font-serif-display page-title">
        Review queue
      </h1>
      <p className="mt-2 max-w-[62ch] text-[16px]" style={{ color: "var(--muted)" }}>
        Escalated, low-confidence, and high-risk cases stored in SQLite. Approve, correct, or reject drafts with an audit trail.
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
        <div className="flex min-w-0 flex-col gap-3 sm:flex-row sm:flex-wrap">
          <MetricCard value={String(waiting.length)} label="Waiting for review" />
          <MetricCard value={String(resolved.length)} label="Resolved" />
          <MetricCard value={String(corrections.length)} label="Corrected or rejected" />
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
              onClick={() => setTab(t.k)}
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

        {tab === "waiting" && (
          <div
            id="panel-waiting"
            role="tabpanel"
            aria-labelledby="tab-waiting"
            className="flex min-w-0 flex-col gap-4"
            tabIndex={0}
          >
            {waiting.length === 0 ? (
              <div className="min-w-0 bg-white p-8 text-center" style={{ border: "1px solid var(--line)", borderRadius: 14 }}>
                <p className="text-[16px]" style={{ color: "var(--ink)" }}>
                  The queue is empty. New escalated questions will appear here.
                </p>
              </div>
            ) : (
              waiting.map((c) => (
                <ReviewCaseCard key={c.id} c={c} reviewer={reviewer} onAction={handleCardAction} />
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
            {resolved.length === 0 ? (
              <p className="p-6 text-[15px]" style={{ color: "var(--muted)" }}>
                Nothing resolved yet. Review a waiting case to see it here.
              </p>
            ) : (
              <table className="w-full min-w-[900px] text-left text-[14px]">
                <thead>
                  <tr style={{ borderBottom: "1px solid var(--line)", color: "var(--muted)" }}>
                    <th className="px-4 py-3 font-medium" scope="col">Id</th>
                    <th className="px-4 py-3 font-medium" scope="col">Question</th>
                    <th className="px-4 py-3 font-medium" scope="col">AI draft</th>
                    <th className="px-4 py-3 font-medium" scope="col">Decision</th>
                    <th className="px-4 py-3 font-medium" scope="col">Final answer</th>
                    <th className="px-4 py-3 font-medium" scope="col">Reviewer</th>
                    <th className="px-4 py-3 font-medium" scope="col">Note</th>
                    <th className="px-4 py-3 font-medium" scope="col">Time</th>
                  </tr>
                </thead>
                <tbody>
                  {resolved.map((c) => (
                    <tr key={c.id} style={{ borderBottom: "1px solid #EAF0F4" }}>
                      <td className="px-4 py-3 tabular-nums">{c.id}</td>
                      <td className="max-w-[240px] px-4 py-3" style={{ overflowWrap: "break-word" }}>{c.question}</td>
                      <td className="max-w-[200px] px-4 py-3" style={{ color: "var(--muted)", overflowWrap: "break-word" }}>
                        {c.tier2_answer ?? c.tier1_answer ?? "—"}
                      </td>
                      <td className="px-4 py-3">
                        {c.review?.decision === "approve"
                          ? "Approved"
                          : c.review?.decision === "edit"
                            ? "Corrected"
                            : "Rejected"}
                      </td>
                      <td className="max-w-[200px] px-4 py-3" style={{ overflowWrap: "break-word" }}>{c.final_answer ?? "—"}</td>
                      <td className="px-4 py-3">{c.review?.reviewer}</td>
                      <td className="max-w-[160px] px-4 py-3" style={{ color: "var(--muted)", overflowWrap: "break-word" }}>
                        {c.review?.note || "—"}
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
