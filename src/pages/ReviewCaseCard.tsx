import { useState } from "react";
import { Check, Clock, PenLine, Play, RotateCcw, X } from "lucide-react";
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
  onClaim,
  onRelease,
}: {
  c: Case;
  reviewer: string;
  onAction: (
    id: number,
    decision: "approve" | "edit" | "reject",
    edited: string | null,
    note: string,
    rejectionReason?: string | null
  ) => Promise<void>;
  onClaim?: (id: number) => Promise<void>;
  onRelease?: (id: number) => Promise<void>;
}) {
  const [correction, setCorrection] = useState("");
  const [rejectionReason, setRejectionReason] = useState("");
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
          Saved to database. The user's My Review Status page has been updated.
        </p>
        <p className="mt-1 text-[14px]" style={{ color: "var(--muted)" }}>
          Case {c.id} · {saved}
        </p>
      </div>
    );
  }

  const doClaim = async () => {
    if (!onClaim) return;
    setErrMsg(null);
    setSubmitting(true);
    try {
      await onClaim(c.id);
    } catch (e) {
      setErrMsg(e instanceof Error ? e.message : "Failed to claim case.");
    } finally {
      setSubmitting(false);
    }
  };

  const doRelease = async () => {
    if (!onRelease) return;
    setErrMsg(null);
    setSubmitting(true);
    try {
      await onRelease(c.id);
    } catch (e) {
      setErrMsg(e instanceof Error ? e.message : "Failed to release case.");
    } finally {
      setSubmitting(false);
    }
  };

  const doAction = async (decision: "approve" | "edit" | "reject") => {
    setErrMsg(null);
    const trimmedNote = note.trim();
    const trimmedReason = rejectionReason.trim();
    const edited = decision === "edit" ? correction.trim() : null;

    if (decision === "edit") {
      if (!edited) {
        setErrMsg("Please enter a corrected answer first.");
        return;
      }
      if (trimmedNote.length < 3) {
        setErrMsg("A reviewer note (at least 3 characters) is required for corrections.");
        return;
      }
    }

    if (decision === "reject") {
      const effectiveReason = trimmedReason || trimmedNote;
      if (effectiveReason.length < 3) {
        setErrMsg("A mandatory rejection reason (at least 3 characters) is required to reject an answer.");
        return;
      }
    }

    setSubmitting(true);
    try {
      await onAction(
        c.id,
        decision,
        edited,
        trimmedNote || (decision === "reject" ? trimmedReason : ""),
        decision === "reject" ? (trimmedReason || trimmedNote) : null
      );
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
      <div className="flex min-w-0 flex-col gap-5 md:flex-row">
        <div className="flex w-full min-w-0 justify-center md:order-2 md:w-[240px] md:shrink-0 md:justify-end">
          <div className="flex w-full min-w-0 flex-col items-center">
            <Gauge score={c.score} size={150} />
            <div className="mt-2 w-full min-w-0">
              <SignalBars c={c} compact />
            </div>
          </div>
        </div>
        <div className="min-w-0 flex-1 md:order-1">
          <div className="mb-2 flex flex-wrap items-center gap-2">
            <span
              className="inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[12px] font-semibold"
              style={{
                background: c.status === "under_review" ? "var(--amber-tint)" : "#EAF0F4",
                color: "var(--ink)",
                border: "1px solid var(--line)",
              }}
            >
              <Clock size={12} aria-hidden="true" />
              {c.status === "under_review"
                ? `Under Review${c.claimed_by ? ` · ${c.claimed_by}` : ""}`
                : "Pending"}
            </span>
            {c.risk_flag && (
              <span
                className="rounded-full px-2.5 py-0.5 text-[12px] font-semibold"
                style={{ background: "var(--red-tint)", color: "#8D251F", border: "1px solid var(--red)" }}
              >
                High-risk safety hold
              </span>
            )}
            {onClaim && c.status === "pending" && (
              <button
                type="button"
                onClick={doClaim}
                disabled={submitting}
                className="inline-flex items-center gap-1 rounded-[8px] px-2.5 text-[12px] font-semibold"
                style={{ background: "var(--paper)", color: "var(--ink)", border: "1px solid var(--line)", minHeight: 30 }}
              >
                <Play size={12} aria-hidden="true" />
                Start review
              </button>
            )}
            {onRelease && c.status === "under_review" && (
              <button
                type="button"
                onClick={doRelease}
                disabled={submitting}
                className="inline-flex items-center gap-1 rounded-[8px] px-2.5 text-[12px] font-semibold"
                style={{ background: "var(--paper)", color: "var(--muted)", border: "1px solid var(--line)", minHeight: 30 }}
              >
                <RotateCcw size={12} aria-hidden="true" />
                Release claim
              </button>
            )}
          </div>

          <h3 className="font-serif-display" style={{ fontSize: 20, lineHeight: 1.3, overflowWrap: "break-word" }}>
            {c.question}
          </h3>
          <p className="mt-1 text-[14px]" style={{ color: "var(--muted)" }}>
            Case {c.id} · {c.subject} · {timeAgo(c.ts)}
            {c.submitted_by_name ? ` · Submitted by ${c.submitted_by_name}` : ""}
          </p>
          {c.options && (
            <p className="mt-2 min-w-0 text-[14px]" style={{ color: "var(--ink)", overflowWrap: "break-word" }}>
              A. {c.options.A} · B. {c.options.B} · C. {c.options.C} · D. {c.options.D}
            </p>
          )}
          <div className="mt-3 rounded-[10px] p-3" style={{ background: "var(--paper)", border: "1px solid var(--line)" }}>
            <p className="text-[12px] font-semibold uppercase tracking-wide" style={{ color: "var(--muted)" }}>
              AI-generated candidate ({c.tier_used === 2 ? "Tier 2 verified" : "Tier 1 draft"})
            </p>
            <p className="font-serif-display mt-1" style={{ fontSize: 17, color: "var(--ink)", overflowWrap: "break-word" }}>
              {c.tier2_answer ?? c.tier1_answer ?? "No draft available"}
            </p>
          </div>
          <p className="mt-2 min-w-0 text-[14px]" style={{ color: "var(--muted)", overflowWrap: "break-word" }}>
            Routing decision: {c.reason}
          </p>
          {c.evidence && c.evidence.length > 0 && (
            <div className="mt-3 rounded-[10px] p-2.5 text-[13px]" style={{ background: "var(--paper)", border: "1px solid var(--line)" }}>
              <span className="font-semibold" style={{ color: "var(--muted)" }}>Supporting evidence: </span>
              {c.evidence.slice(0, 3).map((e) => `${e.title} (${e.source})`).join(" · ")}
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
          placeholder="Provide the verified, accurate educational response..."
        />

        <div className="grid grid-cols-1 gap-2.5 md:grid-cols-2">
          <div>
            <label className="min-w-0 text-[14px] font-medium" style={{ color: "var(--ink)" }} htmlFor={`reject-reason-${c.id}`}>
              Rejection reason (mandatory if rejecting)
            </label>
            <input
              id={`reject-reason-${c.id}`}
              type="text"
              value={rejectionReason}
              onChange={(e) => setRejectionReason(e.target.value)}
              className="mt-1 w-full min-w-0 rounded-[10px] px-3 text-[14px]"
              style={{ border: "1px solid var(--line)", background: "var(--paper)", minHeight: 44 }}
              placeholder="Explain why the AI answer is unsafe or invalid"
            />
          </div>
          <div>
            <label className="min-w-0 text-[14px] font-medium" style={{ color: "var(--ink)" }} htmlFor={`note-${c.id}`}>
              Internal review notes (hidden from users)
            </label>
            <input
              id={`note-${c.id}`}
              type="text"
              value={note}
              onChange={(e) => setNote(e.target.value)}
              className="mt-1 w-full min-w-0 rounded-[10px] px-3 text-[14px]"
              style={{ border: "1px solid var(--line)", background: "var(--paper)", minHeight: 44 }}
              placeholder="Audit notes for clinical review team"
            />
          </div>
        </div>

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
          Reviewing as {reviewer}. All decisions and timestamps are recorded in the audit log.
        </p>
      </div>
    </article>
  );
}
