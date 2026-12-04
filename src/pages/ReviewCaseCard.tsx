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
  onAction: (id: number, decision: "approve" | "edit" | "reject", edited: string | null, note: string) => Promise<void>;
}) {
  const [correction, setCorrection] = useState("");
  const [note, setNote] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [errMsg, setErrMsg] = useState<string | null>(null);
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
          Saved to database. The user will see your decision after refreshing.
        </p>
        <p className="mt-1 text-[14px]" style={{ color: "var(--muted)" }}>
          Case {c.id} · {saved}
        </p>
      </div>
    );
  }

  const doAction = async (decision: "approve" | "edit" | "reject") => {
    setErrMsg(null);
    const trimmedNote = note.trim();
    const edited = decision === "edit" ? correction.trim() : null;
    if ((decision === "edit" || decision === "reject") && trimmedNote.length < 3) {
      setErrMsg("A reviewer note (at least 3 characters) is required for corrections and rejections.");
      return;
    }
    if (decision === "edit" && !edited) {
      setErrMsg("Please enter a corrected answer first.");
      return;
    }
    setSubmitting(true);
    try {
      await onAction(c.id, decision, edited, trimmedNote);
      setSaved(
        decision === "approve" ? "Draft approved" : decision === "edit" ? "Correction saved" : "Answer rejected"
      );
    } catch (e) {
      setErrMsg(e instanceof Error ? e.message : "Failed to submit review.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <article
      className="min-w-0 bg-white p-5"
      style={{ border: "1px solid var(--line)", borderRadius: 14 }}
      aria-label={`Waiting case ${c.id}, confidence ${c.score.toFixed(2)}`}
    >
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
              {c.tier2_answer ?? c.tier1_answer ?? "No draft available"}
            </span>
          </p>
          <p className="mt-1 min-w-0 text-[14px]" style={{ color: "var(--muted)", overflowWrap: "break-word" }}>
            {c.reason}
            {c.risk_flag && " High-risk topic rule applied."}
          </p>
          {c.evidence && c.evidence.length > 0 && (
            <div className="mt-3 rounded-[10px] p-2.5 text-[13px]" style={{ background: "var(--paper)", border: "1px solid var(--line)" }}>
              <span className="font-semibold" style={{ color: "var(--muted)" }}>Evidence: </span>
              {c.evidence.slice(0, 2).map((e) => `${e.title} (${e.source})`).join(" · ")}
            </div>
          )}
        </div>
      </div>

      {errMsg && (
        <div className="mt-3 rounded-[10px] px-3 py-2 text-[14px]" style={{ background: "var(--red-tint)", border: "1px solid var(--red)" }} role="alert">
          {errMsg}
        </div>
      )}

      <div className="mt-4 flex min-w-0 flex-col gap-2.5">
        <label className="min-w-0 text-[14px] font-medium" style={{ color: "var(--ink)" }} htmlFor={`correction-${c.id}`}>
          Corrected answer (required for Save correction)
        </label>
        <textarea
          id={`correction-${c.id}`}
          value={correction}
          onChange={(e) => setCorrection(e.target.value)}
          rows={2}
          className="w-full min-w-0 rounded-[10px] px-3 py-2 text-[15px]"
          style={{ border: "1px solid var(--line)", background: "var(--paper)", minHeight: 56 }}
          placeholder="Type an accurate educational answer with appropriate safety framing"
        />
        <label className="min-w-0 text-[14px] font-medium" style={{ color: "var(--ink)" }} htmlFor={`note-${c.id}`}>
          Reviewer note (required for edits and rejections)
        </label>
        <input
          id={`note-${c.id}`}
          type="text"
          value={note}
          onChange={(e) => setNote(e.target.value)}
          className="w-full min-w-0 rounded-[10px] px-3 text-[15px]"
          style={{ border: "1px solid var(--line)", background: "var(--paper)", minHeight: 44 }}
          placeholder="Reason for approval, correction, or rejection"
        />
        <div className="mt-1 flex min-w-0 flex-col gap-2 sm:flex-row sm:flex-wrap">
          <button
            onClick={() => doAction("approve")}
            disabled={submitting}
            className="inline-flex items-center justify-center gap-2 rounded-[10px] px-4 text-[14px] font-semibold disabled:opacity-50"
            style={{ background: "var(--teal)", color: "#fff", minHeight: 44 }}
          >
            <Check size={16} aria-hidden="true" focusable="false" />
            Approve draft
          </button>
          <button
            onClick={() => doAction("edit")}
            disabled={!correction.trim() || submitting}
            className="inline-flex items-center justify-center gap-2 rounded-[10px] px-4 text-[14px] font-semibold disabled:opacity-50"
            style={{ background: "#fff", color: "var(--ink)", border: "1px solid var(--line)", minHeight: 44 }}
          >
            <PenLine size={16} aria-hidden="true" focusable="false" />
            Save correction
          </button>
          <button
            onClick={() => doAction("reject")}
            disabled={submitting}
            className="inline-flex items-center justify-center gap-2 rounded-[10px] px-4 text-[14px] font-semibold disabled:opacity-50"
            style={{ background: "#fff", color: "var(--red)", border: "1px solid var(--line)", minHeight: 44 }}
          >
            <X size={16} aria-hidden="true" focusable="false" />
            Reject answer
          </button>
        </div>
        <p className="text-[13px]" style={{ color: "var(--muted)" }}>
          Reviewing as {reviewer}. Prototype review is for educational workflow verification, not certified clinical sign-off.
        </p>
      </div>
    </article>
  );
}
