import type { Case } from "../types";

function Bar({ label, value, hint }: { label: string; value: number; hint: string }) {
  const pct = Math.round(value * 100);
  return (
    <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1 py-1.5 sm:flex-nowrap">
      <div className="w-full shrink-0 sm:w-36">
        <div className="text-[14px] leading-tight" style={{ color: "var(--ink)" }}>
          {label}
        </div>
        <div className="text-[12px]" style={{ color: "var(--muted)" }}>
          {hint}
        </div>
      </div>
      <div className="flex min-w-0 flex-1 items-center gap-2">
        <div
          className="h-[8px] min-w-0 flex-1 rounded-full"
          style={{ background: "#E6EDF1" }}
          role="img"
          aria-label={`${label} ${value.toFixed(2)}`}
        >
          <div
            className="h-full rounded-full"
            style={{ width: `${pct}%`, background: "var(--teal)" }}
          />
        </div>
        <div
          className="w-12 shrink-0 text-right text-[14px] tabular-nums"
          style={{ color: "var(--ink)" }}
          aria-hidden="true"
        >
          {value.toFixed(2)}
        </div>
      </div>
    </div>
  );
}

export default function SignalBars({ c }: { c: Case }) {
  return (
    <div className="mt-1 min-w-0">
      <Bar label="Token probability" value={c.signals.s1} hint="How likely the wording was" />
      <Bar label="Self-consistency" value={c.signals.s2} hint="Same answer when asked again" />
      <Bar label="Self-rated certainty" value={c.signals.s3} hint="How sure the model said it was" />
      <dl className="mt-3 grid min-w-0 grid-cols-1 gap-2 text-[14px] sm:grid-cols-2">
        <div className="flex min-w-0 flex-wrap gap-x-2 gap-y-0.5">
          <dt style={{ color: "var(--muted)" }}>Answered by:</dt>
          <dd style={{ color: "var(--ink)", overflowWrap: "break-word" }}>
            {c.tier_used === 2 ? "Stronger model (tier 2)" : "Small model (tier 1)"}
          </dd>
        </div>
        <div className="flex min-w-0 flex-wrap gap-x-2 gap-y-0.5">
          <dt style={{ color: "var(--muted)" }}>High-risk rule:</dt>
          <dd style={{ color: "var(--ink)", overflowWrap: "break-word" }}>
            {c.risk_flag ? `Matched ${c.risk_reason}` : "No match"}
          </dd>
        </div>
        {c.tier2_score !== null && (
          <div className="flex min-w-0 flex-wrap gap-x-2 gap-y-0.5">
            <dt style={{ color: "var(--muted)" }}>Re-check score:</dt>
            <dd style={{ color: "var(--ink)" }}>{c.tier2_score.toFixed(2)}</dd>
          </div>
        )}
        <div className="flex min-w-0 flex-wrap gap-x-2 gap-y-0.5">
          <dt style={{ color: "var(--muted)" }}>Combined score:</dt>
          <dd style={{ color: "var(--ink)", overflowWrap: "break-word" }}>
            0.4 × s1 + 0.3 × s2 + 0.3 × s3 = {c.score.toFixed(2)}
          </dd>
        </div>
      </dl>
    </div>
  );
}
