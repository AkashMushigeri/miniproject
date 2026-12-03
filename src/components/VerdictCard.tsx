import { useState } from "react";
import { Check, CheckCheck, Hand, ChevronDown } from "lucide-react";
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
    c.band === "green"
      ? "Answered directly"
      : c.band === "yellow"
        ? "Re-checked by the stronger model"
        : "Held for a human reviewer";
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

export default function VerdictCard({
  c,
  gaugeSize = 190,
  showDetail = true,
}: {
  c: Case;
  gaugeSize?: number;
  showDetail?: boolean;
}) {
  const [open, setOpen] = useState(false);

  const isPending = c.status === "pending";
  const isResolved = c.status === "resolved";

  // what answer text to show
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
      aria-label={`Case ${c.id}: ${c.band === "green" ? "answered directly" : c.band === "yellow" ? "re-checked by the stronger model" : "held for a human reviewer"}, confidence ${c.score.toFixed(2)}`}
    >
      {/* Stack: gauge above text on narrow screens, side-by-side on md+ */}
      <div className="flex min-w-0 flex-col gap-5 p-5 sm:p-6 lg:flex-row lg:gap-8">
        <div className="flex min-w-0 justify-center lg:order-2 lg:w-[220px] lg:shrink-0 lg:justify-end">
          <Gauge score={c.score} size={gaugeSize} />
        </div>
        <div className="min-w-0 flex-1 lg:order-1">
          <div className="flex flex-wrap items-center gap-2">
            <Chip c={c} />
            {c.risk_flag && (
              <span
                className="inline-flex min-h-[44px] items-center rounded-full px-3 py-1.5 text-[13px] font-medium"
                style={{
                  background: "var(--red-tint)",
                  color: "var(--ink)",
                  border: "1px solid var(--red)",
                }}
              >
                High-risk topic rule applied
              </span>
            )}
            <span className="text-[14px]" style={{ color: "var(--muted)" }}>
              Case {c.id} · {c.subject} · {c.score.toFixed(2)}
            </span>
          </div>

          <div className="mt-3 min-w-0">
            {isPending ? (
              <p
                className="font-serif-display"
                style={{ fontSize: 22, lineHeight: 1.35, color: "var(--ink)", overflowWrap: "break-word" }}
              >
                Waiting for a human reviewer to check this answer.
              </p>
            ) : isResolved && c.review?.decision === "reject" ? (
              <p
                className="font-serif-display"
                style={{ fontSize: 22, lineHeight: 1.35, color: "var(--ink)", overflowWrap: "break-word" }}
              >
                This answer was rejected by the reviewer and is not shown.
              </p>
            ) : (
              <p
                className="font-serif-display"
                style={{ fontSize: 22, lineHeight: 1.35, color: "var(--ink)", overflowWrap: "break-word" }}
              >
                {answerLine}
              </p>
            )}
            <p className="mt-2 text-[16px]" style={{ color: "var(--muted)", overflowWrap: "break-word" }}>
              {c.reason}
            </p>
            {isResolved && c.review && (
              <p className="mt-2 text-[14px]" style={{ color: "var(--ink)", overflowWrap: "break-word" }}>
                Reviewed by {c.review.reviewer}:{" "}
                {c.review.decision === "approve"
                  ? "approved"
                  : c.review.decision === "edit"
                    ? "corrected"
                    : "rejected"}
                {c.review.decision === "edit" && c.review.edited_answer
                  ? ` — ${c.review.edited_answer}`
                  : ""}
                {c.review.note ? ` · Note: ${c.review.note}` : ""}
              </p>
            )}
          </div>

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
        </div>
      </div>
    </article>
  );
}
