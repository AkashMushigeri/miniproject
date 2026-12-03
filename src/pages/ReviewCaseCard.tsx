import { useState } from "react";
import { Check, PenLine, X } from "lucide-react";
import type { Case } from "../types";
import Gauge from "../components/Gauge";
import SignalBars from "../components/SignalBars";

function timeAgo(ts: string) {
  const diff = Date.now() - +new Date(ts);
  const mins = Math.max(1, Math.round(diff / 60000));
  if (mins < 60) return `${mins} min ago`;
  const hrs = Math.round(mins / 60);
  if (hrs < 24) return `${hrs} h ago`;
  return new Date(ts).toLocaleString();
}

export default function ReviewCaseCard({
  c,
  reviewer,
  onAction,
}: {
  c: Case;
  reviewer: string;
  onAction: (id: number, decision: "approve" | "edit" | "reject", edited: string | null, note: string) => void;
}) {
  const [correction, setCorrection] = useState("");
  const [note, setNote] = useState("");
  const [saved, setSaved] = useState<string | null>(null);

  if (saved) {
    return (
      <div
        className="min-w-0 bg-white p-5"
        style={{ border: "1px solid var(--line)", borderRadius: 14 }}
        role="status"
        aria-live="polite"
      >
        <p className="text-[15px]" style={{ color: "var(--ink)" }}>
          Saved. The user will see your decision.
        </p>
        <p className="mt-1 text-[14px]" style={{ color: "var(--muted)" }}>
          Case {c.id} · {saved}
        </p>
      </div>
    );
  }

  const doAction = (decision: "approve" | "edit" | "reject") => {
    const edited = decision === "edit" ? correction.trim() : null;
    onAction(c.id, decision, edited, note.trim());
    setSaved(
      decision === "approve" ? "Draft approved" : decision === "edit" ? "Correction saved" : "Answer rejected"
    );
  };

  return (
    <article
      className="min-w-0 bg-white p-5"
      style={{ border: "1px solid var(--line)", borderRadius: 14 }}
      aria-label={`Waiting case ${c.id}, confidence ${c.score.toFixed(2)}`}
    >
      {/* Stack on mobile: gauge above text; side-by-side on md+ */}
      <div className="flex min-w-0 flex-col gap-4 md:flex-row">
        <div className="flex min-w-0 justify-center md:order-2 md:w-[190px] md:shrink-0 md:justify-end">
          <div className="flex min-w-0 flex-col items-center">
            <Gauge score={c.score} size={150} />
            <div className="mt-2 w-full min-w-0">
              <SignalBars c={c} />
            </div>
          </div>
        </div>
        <div className="min-w-0 flex-1 md:order-1">
          <h3 className="font-serif-display" style={{ fontSize: 20, lineHeight: 1.3, overflowWrap: "break-word" }}>
            {c.question}
          </h3>
          <p className="mt-1 text-[14px]" style={{ color: "var(--muted)" }}>
            Case {c.id} · {c.subject} · {timeAgo(c.ts)}
          </p>
          {c.options && (
            <p className="mt-2 min-w-0 text-[14px]" style={{ color: "var(--ink)", overflowWrap: "break-word" }}>
              A. {c.options.A} · B. {c.options.B} · C. {c.options.C} · D. {c.options.D}
            </p>
          )}
          <p className="mt-3 min-w-0 text-[15px]" style={{ overflowWrap: "break-word" }}>
            <span style={{ color: "var(--muted)" }}>AI draft: </span>
            <span className="font-serif-display" style={{ fontSize: 17 }}>
              {c.tier2_answer ?? c.tier1_answer}
            </span>
          </p>
          <p className="mt-1 min-w-0 text-[14px]" style={{ color: "var(--muted)", overflowWrap: "break-word" }}>
            {c.reason}
            {c.risk_flag && " High-risk topic rule applied."}
          </p>
        </div>
      </div>

      <div className="mt-4 flex min-w-0 flex-col gap-2.5">
        <label className="min-w-0 text-[14px] font-medium" style={{ color: "var(--ink)" }} htmlFor={`correction-${c.id}`}>
          Corrected answer (needed for Save correction)
        </label>
        <textarea
          id={`correction-${c.id}`}
          value={correction}
          onChange={(e) => setCorrection(e.target.value)}
          rows={2}
          className="w-full min-w-0 rounded-[10px] px-3 py-2 text-[15px]"
          style={{ border: "1px solid var(--line)", background: "var(--paper)", minHeight: 56 }}
          placeholder="Type the correct answer here"
        />
        <label className="min-w-0 text-[14px] font-medium" style={{ color: "var(--ink)" }} htmlFor={`note-${c.id}`}>
          Note for the log (optional)
        </label>
        <input
          id={`note-${c.id}`}
          type="text"
          value={note}
          onChange={(e) => setNote(e.target.value)}
          className="w-full min-w-0 rounded-[10px] px-3 text-[15px]"
          style={{ border: "1px solid var(--line)", background: "var(--paper)", minHeight: 44 }}
          placeholder="Why did you decide this?"
        />
        <div className="mt-1 flex min-w-0 flex-col gap-2 sm:flex-row sm:flex-wrap">
          <button
            onClick={() => doAction("approve")}
            className="inline-flex items-center justify-center gap-2 rounded-[10px] px-4 text-[14px] font-semibold"
            style={{ background: "var(--teal)", color: "#fff", minHeight: 44 }}
          >
            <Check size={16} aria-hidden="true" focusable="false" />
            Approve draft
          </button>
          <button
            onClick={() => doAction("edit")}
            disabled={!correction.trim()}
            className="inline-flex items-center justify-center gap-2 rounded-[10px] px-4 text-[14px] font-semibold disabled:opacity-50"
            style={{ background: "#fff", color: "var(--ink)", border: "1px solid var(--line)", minHeight: 44 }}
            aria-disabled={!correction.trim()}
            title={!correction.trim() ? "Type a corrected answer first" : undefined}
          >
            <PenLine size={16} aria-hidden="true" focusable="false" />
            Save correction
          </button>
          <button
            onClick={() => doAction("reject")}
            className="inline-flex items-center justify-center gap-2 rounded-[10px] px-4 text-[14px] font-semibold"
            style={{ background: "#fff", color: "var(--red)", border: "1px solid var(--line)", minHeight: 44 }}
          >
            <X size={16} aria-hidden="true" focusable="false" />
            Reject answer
          </button>
        </div>
        <p className="text-[13px]" style={{ color: "var(--muted)" }}>
          Acting as {reviewer || "reviewer1"}. Decisions appear in Chat after Refresh.
        </p>
      </div>
    </article>
  );
}
