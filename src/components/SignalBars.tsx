import type { Case } from "../types";

function Bar({ label, value, hint }: { label: string; value: number; hint: string }) {
  const pct = Math.round(Math.max(0, Math.min(1, value)) * 100);
  return (
    <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1 py-1.5 sm:flex-nowrap">
      <div className="w-full shrink-0 sm:w-40">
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
  const isCalibrated = c.calibrated_prob !== null && c.calibrated_prob !== undefined;
  return (
    <div className="mt-1 min-w-0">
      <Bar
        label="S1 · Model probability"
        value={c.signals.s1}
        hint={isCalibrated ? "Tier 1 option probability" : "Retrieval match score (uncalibrated)"}
      />
      <Bar
        label="S2 · Answer consistency"
        value={c.signals.s2}
        hint="Agreement across TF-IDF & BM25 views"
      />
      <Bar
        label="S3 · Evidence support"
        value={c.signals.s3}
        hint="Relevance of retrieved medical text"
      />
      <dl className="mt-3 grid min-w-0 grid-cols-1 gap-2 text-[14px] sm:grid-cols-2">
        <div className="flex min-w-0 flex-wrap gap-x-2 gap-y-0.5">
          <dt style={{ color: "var(--muted)" }}>Answered by:</dt>
          <dd style={{ color: "var(--ink)", overflowWrap: "break-word" }}>
            {c.tier_used === 2 ? "Tier 2 BM25/GBDT verifier" : "Tier 1 lightweight model"}
          </dd>
        </div>
        <div className="flex min-w-0 flex-wrap gap-x-2 gap-y-0.5">
          <dt style={{ color: "var(--muted)" }}>High-risk rule:</dt>
          <dd style={{ color: "var(--ink)", overflowWrap: "break-word" }}>
            {c.risk_flag ? c.risk_reason || "High-risk medical rule matched" : "No match"}
          </dd>
        </div>
        {c.tier2_score !== null && (
          <div className="flex min-w-0 flex-wrap gap-x-2 gap-y-0.5">
            <dt style={{ color: "var(--muted)" }}>Tier 2 score:</dt>
            <dd style={{ color: "var(--ink)" }}>{c.tier2_score.toFixed(2)}</dd>
          </div>
        )}
        <div className="flex min-w-0 flex-wrap gap-x-2 gap-y-0.5">
          <dt style={{ color: "var(--muted)" }}>Composite score:</dt>
          <dd style={{ color: "var(--ink)", overflowWrap: "break-word" }}>
            0.4×S1 + 0.3×S2 + 0.3×S3 = {c.score.toFixed(2)}
          </dd>
        </div>
        {isCalibrated && (
          <div className="flex min-w-0 flex-wrap gap-x-2 gap-y-0.5">
            <dt style={{ color: "var(--muted)" }}>Calibrated prob:</dt>
            <dd style={{ color: "var(--ink)" }}>{(c.calibrated_prob! * 100).toFixed(1)}%</dd>
          </div>
        )}
        {typeof c.latency_ms === "number" && (
          <div className="flex min-w-0 flex-wrap gap-x-2 gap-y-0.5">
            <dt style={{ color: "var(--muted)" }}>Latency:</dt>
            <dd style={{ color: "var(--ink)" }}>{c.latency_ms.toFixed(1)} ms ({c.calls} call{c.calls > 1 ? "s" : ""})</dd>
          </div>
        )}
      </dl>
    </div>
  );
}
