import { useState } from "react";
import { Check, CheckCheck, Hand, ChevronDown, ExternalLink, AlertOctagon } from "lucide-react";
import type { Case } from "../types";
import Gauge from "./Gauge";
import SignalBars from "./SignalBars";

function chipStyle(band: Case["band"]) {
  if (band === "green") return { bg: "var(--green-tint)", dot: "var(--green)", text: "var(--ink)" };
  if (band === "yellow") return { bg: "var(--amber-tint)", dot: "var(--amber)", text: "var(--ink)" };
  return { bg: "var(--red-tint)", dot: "var(--red)", text: "var(--ink)" };
}

function Chip({ c }: { c: Case }) {
  const s = chipStyle(c.band);
  const label =
    c.status === "under_review"
      ? "Under human review"
      : c.band === "green"
        ? "Answered directly (Tier 1)"
        : c.band === "yellow"
          ? "Verified by Tier 2"
          : "Held for human review";
  const Icon = c.band === "green" ? Check : c.band === "yellow" ? CheckCheck : Hand;
  return (
    <span
      className="inline-flex items-center gap-2 rounded-full px-3 py-1.5 text-[14px] font-medium"
      style={{ background: s.bg, color: s.text, border: "1px solid var(--line)" }}
    >
      <span
        className="inline-block h-2 w-2 rounded-full"
        style={{ background: s.dot }}
        aria-hidden="true"
      />
      <Icon size={15} strokeWidth={2.2} aria-hidden="true" focusable="false" />
      {label}
    </span>
  );
}

function renderInlineBold(text: string): React.ReactNode {
  const parts = text.split(/(\*\*[^*]+\*\*)/g);
  return parts.map((part, idx) => {
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return (
        <strong key={idx} className="font-semibold" style={{ color: "var(--ink)" }}>
          {part.slice(2, -2)}
        </strong>
      );
    }
    return <span key={idx}>{part}</span>;
  });
}

function FormattedAnswer({ text }: { text: string }) {
  const trimmed = (text || "").trim();
  if (!trimmed) return null;

  const isStructured = trimmed.includes("\n") || trimmed.startsWith("### ");
  if (!isStructured) {
    return (
      <p
        className="font-serif-display"
        style={{ fontSize: 21, lineHeight: 1.35, color: "var(--ink)", overflowWrap: "break-word" }}
      >
        {trimmed}
      </p>
    );
  }

  const lines = trimmed.split(/\r?\n/);
  const blocks: React.ReactNode[] = [];
  let bullets: string[] = [];

  const flushBullets = (keyPrefix: string) => {
    if (bullets.length === 0) return;
    blocks.push(
      <ul key={keyPrefix} className="mt-1.5 list-disc space-y-1.5 pl-5 text-[15.5px] leading-relaxed" style={{ color: "var(--ink)" }}>
        {bullets.map((b, i) => (
          <li key={i} style={{ overflowWrap: "break-word" }}>
            {renderInlineBold(b)}
          </li>
        ))}
      </ul>
    );
    bullets = [];
  };

  lines.forEach((rawLine, idx) => {
    const line = rawLine.trim();
    if (!line) {
      flushBullets(`ul-${idx}`);
      return;
    }
    if (line.startsWith("### ") || line.startsWith("## ")) {
      flushBullets(`ul-${idx}`);
      const heading = line.replace(/^#{2,3}\s+/, "");
      blocks.push(
        <h3
          key={`h-${idx}`}
          className="font-serif-display mt-3 first:mt-0"
          style={{ fontSize: 19, lineHeight: 1.3, color: "var(--ink)", overflowWrap: "break-word" }}
        >
          {heading}
        </h3>
      );
      return;
    }
    if (line.startsWith("- ") || line.startsWith("* ")) {
      bullets.push(line.slice(2).trim());
      return;
    }
    flushBullets(`ul-${idx}`);
    blocks.push(
      <p key={`p-${idx}`} className="mt-1.5 text-[15.5px] leading-relaxed first:mt-0" style={{ color: "var(--ink)", overflowWrap: "break-word" }}>
        {renderInlineBold(line)}
      </p>
    );
  });
  flushBullets("ul-end");

  return <div className="min-w-0">{blocks}</div>;
}

export default function VerdictCard({
  c,
  gaugeSize = 190,
  showDetail = true,
  onRequestReview,
}: {
  c: Case;
  gaugeSize?: number;
  showDetail?: boolean;
  onRequestReview?: (caseId: number) => Promise<void>;
}) {
  const [open, setOpen] = useState(false);
  const [requestingReview, setRequestingReview] = useState(false);
  const [reviewReqErr, setReviewReqErr] = useState<string | null>(null);

  const isPending = c.status === "pending" || c.status === "under_review";
  const isUnderReview = c.status === "under_review";
  const isResolved = c.status === "resolved";
  const isUncalibrated = c.confidence_label?.includes("uncalibrated");

  let answerLine: string | null = null;
  if (isPending) answerLine = null;
  else if (isResolved && c.review) {
    if (c.review.decision === "reject") answerLine = null;
    else answerLine = c.final_answer;
  } else {
    answerLine = c.final_answer ?? c.tier1_answer;
  }

  return (
    <article
      className="w-full min-w-0 bg-white"
      style={{ border: "1px solid var(--line)", borderRadius: 18 }}
      aria-label={`Case ${c.id}: ${c.band === "green" ? "answered directly" : c.band === "yellow" ? "verified by tier 2" : "held for human review"}, confidence ${c.score.toFixed(2)}`}
    >
      <div className="flex min-w-0 flex-col gap-5 p-5 sm:p-6 lg:flex-row lg:gap-8">
        <div className="flex min-w-0 flex-col items-center lg:order-2 lg:w-[220px] lg:shrink-0 lg:items-end">
          <Gauge score={c.score} size={gaugeSize} />
          {c.confidence_label && (
            <span
              className="mt-1.5 rounded-full px-2.5 py-0.5 text-[12px] font-medium"
              style={{
                background: isUncalibrated ? "var(--amber-tint)" : "var(--teal-tint)",
                color: isUncalibrated ? "var(--amber-dark)" : "var(--ink)",
                border: "1px solid var(--line)",
              }}
            >
              {isUncalibrated ? "Uncalibrated (retrieval)" : "Calibrated"}
            </span>
          )}
        </div>

        <div className="min-w-0 flex-1 lg:order-1">
          <div className="flex flex-wrap items-center gap-2">
            <Chip c={c} />
            {c.risk_flag && (
              <span
                className="inline-flex min-h-[36px] items-center rounded-full px-3 py-1 text-[13px] font-medium"
                style={{
                  background: "var(--red-tint)",
                  color: "var(--ink)",
                  border: "1px solid var(--red)",
                }}
              >
                High-risk safety rule applied
              </span>
            )}
            <span className="text-[14px]" style={{ color: "var(--muted)" }}>
              {c.id > 0 ? `Case ${c.id} · ` : ""}{c.subject} · {c.score.toFixed(2)}
            </span>
          </div>

          {c.emergency_advice && (
            <div
              className="mt-3 flex items-start gap-2.5 rounded-[10px] px-3.5 py-3 text-[14px] font-medium"
              style={{ background: "var(--red-tint)", border: "1px solid var(--red)", color: "var(--ink)" }}
              role="alert"
            >
              <AlertOctagon size={18} className="mt-0.5 shrink-0" style={{ color: "var(--red)" }} aria-hidden="true" />
              <span>{c.emergency_advice}</span>
            </div>
          )}

          <div className="mt-3 min-w-0">
            {isPending ? (
              <p
                className="font-serif-display"
                style={{ fontSize: 21, lineHeight: 1.35, color: "var(--ink)", overflowWrap: "break-word" }}
              >
                {isUnderReview
                  ? "Under clinical review — a reviewer is currently evaluating this question."
                  : c.clarification_needed
                    ? "Clarification needed — please provide a bit more clinical or educational context."
                    : c.is_abstained && !c.risk_flag && c.reason?.startsWith("Out of scope")
                      ? "Outside healthcare scope — ConfiRoute only answers educational medical and healthcare questions."
                      : c.is_abstained && !c.risk_flag
                        ? "Insufficient verified evidence to answer safely from the local knowledge base."
                        : "Held for human review. Unverified or high-risk drafts are not released directly."}
              </p>
            ) : isResolved && c.review?.decision === "reject" ? (
              <div className="space-y-1.5">
                <p
                  className="font-serif-display"
                  style={{ fontSize: 21, lineHeight: 1.35, color: "var(--ink)", overflowWrap: "break-word" }}
                >
                  This draft answer was rejected by the reviewer and is not shown.
                </p>
                {c.review.rejection_reason && (
                  <p className="text-[14px]" style={{ color: "var(--red)" }}>
                    Reason: {c.review.rejection_reason}
                  </p>
                )}
              </div>
            ) : (
              <FormattedAnswer text={answerLine || ""} />
            )}
            <p className="mt-2 text-[15px]" style={{ color: "var(--muted)", overflowWrap: "break-word" }}>
              {c.reason}
            </p>
            {isResolved && c.review && (
              <p className="mt-2 text-[14px]" style={{ color: "var(--ink)", overflowWrap: "break-word" }}>
                Review outcome:{" "}
                {c.review.decision === "approve"
                  ? "Approved"
                  : c.review.decision === "edit"
                    ? "Corrected by clinical review"
                    : "Rejected"}
                {c.review.note ? ` · ${c.review.reviewer} · Note: ${c.review.note}` : ""}
              </p>
            )}
          </div>

          {c.evidence && c.evidence.length > 0 && (
            <div className="mt-4">
              <p className="text-[13px] font-semibold" style={{ color: "var(--muted)" }}>
                Retrieved evidence references
              </p>
              <ul className="mt-1.5 flex flex-col gap-1.5">
                {c.evidence.slice(0, 3).map((ev) => (
                  <li
                    key={ev.doc_id}
                    className="rounded-[10px] px-3 py-2 text-[13px]"
                    style={{ background: "var(--paper)", border: "1px solid var(--line)" }}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2 font-medium" style={{ color: "var(--ink)" }}>
                      <span>
                        {ev.title} <span style={{ color: "var(--muted)" }}>({ev.source})</span>
                      </span>
                      {ev.url && (
                        <a
                          href={ev.url}
                          target="_blank"
                          rel="noreferrer noopener"
                          className="inline-flex items-center gap-1 underline"
                          style={{ color: "var(--teal)" }}
                        >
                          Source <ExternalLink size={12} aria-hidden="true" />
                        </a>
                      )}
                    </div>
                    <p className="mt-1 line-clamp-2 text-[12px]" style={{ color: "var(--muted)" }}>
                      {ev.snippet}
                    </p>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {showDetail && (
            <details
              className="mt-4 min-w-0 rounded-[10px] px-3 py-1"
              style={{ border: "1px solid var(--line)", background: "var(--paper)" }}
              onToggle={(e) => setOpen((e.target as HTMLDetailsElement).open)}
            >
              <summary
                className="flex min-h-[44px] items-center justify-between gap-2 text-[14px] font-medium"
                aria-expanded={open}
              >
                <span style={{ color: "var(--teal)" }}>How this score was built</span>
                <ChevronDown
                  size={18}
                  aria-hidden="true"
                  focusable="false"
                  style={{
                    transform: open ? "rotate(180deg)" : "none",
                    transition: "transform 150ms",
                    color: "var(--muted)",
                    flexShrink: 0,
                  }}
                />
              </summary>
              <div className="min-w-0 pb-3 pt-1">
                <SignalBars c={c} />
              </div>
            </details>
          )}

          {onRequestReview && c.status === "answered" && c.id > 0 && (
            <div className="mt-3 flex flex-wrap items-center gap-2">
              <button
                type="button"
                disabled={requestingReview}
                onClick={async () => {
                  setReviewReqErr(null);
                  setRequestingReview(true);
                  try {
                    await onRequestReview(c.id);
                  } catch (err) {
                    setReviewReqErr(err instanceof Error ? err.message : "Could not submit for review.");
                  } finally {
                    setRequestingReview(false);
                  }
                }}
                className="inline-flex items-center gap-1.5 rounded-[9px] px-3 text-[13px] font-semibold disabled:opacity-50"
                style={{ background: "var(--paper)", color: "var(--ink)", border: "1px solid var(--line)", minHeight: 38 }}
              >
                <Hand size={14} aria-hidden="true" />
                {requestingReview ? "Submitting…" : "Submit for human review"}
              </button>
              {reviewReqErr && (
                <span className="text-[12px]" style={{ color: "var(--red)" }}>
                  {reviewReqErr}
                </span>
              )}
            </div>
          )}

          <p className="mt-3 text-[12px]" style={{ color: "var(--muted)" }}>
            ConfiRoute is an educational AI prototype. It does not provide professional medical diagnosis,
            treatment or emergency medical services.
          </p>
        </div>
      </div>
    </article>
  );
}
