import { Download, CheckCircle2 } from "lucide-react";
import type { Case } from "../types";
import MetricCard from "../components/MetricCard";
import TriageBar from "../components/TriageBar";
import AlertBanner from "../components/AlertBanner";
import { ScoreHistogram, EscalationLine } from "../components/Charts";
import { downloadCSV } from "../lib/mockBackend";

interface DashboardProps {
  cases: Case[];
  alertLimits: { escPct: number; backlog: number; repeatLow: number };
}

export default function DashboardPage({ cases, alertLimits }: DashboardProps) {
  const total = cases.length;
  const green = cases.filter((c) => c.band === "green").length;
  const amber = cases.filter((c) => c.band === "yellow").length;
  const red = cases.filter((c) => c.route === "human").length;
  const waiting = cases.filter((c) => c.status === "pending").length;
  const resolved = cases.filter((c) => c.status === "resolved").length;
  const direct = green;
  const answeredWithoutHuman = cases.filter((c) => c.status !== "pending" && c.route !== "human").length;
  // "Answered without a human" = direct + tier2 answered
  const avgCalls = total ? (cases.reduce((s, c) => s + c.calls, 0) / total).toFixed(2) : "—";

  // alerts
  const alerts: string[] = [];
  const last20 = [...cases].sort((a, b) => +new Date(b.ts) - +new Date(a.ts)).slice(0, 20);
  if (last20.length > 0) {
    const escRate = (last20.filter((c) => c.route === "human").length / last20.length) * 100;
    if (escRate > alertLimits.escPct) {
      alerts.push(
        `Escalation rate is ${Math.round(escRate)}% over the last ${last20.length} queries, above the limit of ${alertLimits.escPct}%.`
      );
    }
  }
  if (waiting > alertLimits.backlog) {
    alerts.push(`Review backlog is ${waiting} waiting, above the limit of ${alertLimits.backlog}.`);
  }
  // repeated low-confidence in same subject (score < 0.50)
  const bySubject: Record<string, number> = {};
  cases.forEach((c) => {
    if (c.score < 0.5) bySubject[c.subject] = (bySubject[c.subject] || 0) + 1;
  });
  Object.entries(bySubject).forEach(([subj, n]) => {
    if (n >= alertLimits.repeatLow && alertLimits.repeatLow > 0) {
      alerts.push(
        `${n} low-confidence answers (below 0.50) in ${subj}. Review the subject for unclear questions.`
      );
    }
  });

  const downloadAll = () => {
    downloadCSV(
      "confiroute_results.csv",
      cases.map((c) => ({
        id: c.id,
        ts: c.ts,
        question: c.question,
        subject: c.subject,
        s1: c.signals.s1,
        s2: c.signals.s2,
        s3: c.signals.s3,
        score: c.score,
        risk_flag: c.risk_flag,
        route: c.route,
        band: c.band,
        status: c.status,
        tier_used: c.tier_used,
        tier1_answer: c.tier1_answer,
        tier2_answer: c.tier2_answer ?? "",
        tier2_score: c.tier2_score ?? "",
        final_answer: c.final_answer ?? "",
        reason: c.reason,
        calls: c.calls,
        reviewer: c.review?.reviewer ?? "",
        decision: c.review?.decision ?? "",
        note: c.review?.note ?? "",
      }))
    );
  };

  return (
    <div className="mx-auto w-full min-w-0" style={{ maxWidth: 1180 }}>
      <h1 className="font-serif-display page-title">
        Dashboard
      </h1>
      <p className="mt-2 max-w-[62ch] text-[16px]" style={{ color: "var(--muted)" }}>
        How queries are being routed, how sure the system is, and where humans are needed.
      </p>

      <div className="mt-[28px] flex min-w-0 flex-col gap-5">
        {/* alerts */}
        {alerts.length === 0 ? (
          <div
            className="flex min-w-0 items-center gap-2 rounded-[10px] px-4 py-3 text-[15px]"
            style={{ background: "var(--green-tint)", border: "1px solid var(--line)" }}
            role="status"
          >
            <CheckCircle2 size={18} aria-hidden="true" focusable="false" style={{ color: "var(--green)", flexShrink: 0 }} />
            <span>No active alerts.</span>
          </div>
        ) : (
          <div className="flex min-w-0 flex-col gap-2" role="alert">
            {alerts.map((a, i) => (
              <AlertBanner key={i} text={a} />
            ))}
          </div>
        )}

        {/* metrics */}
        <div className="flex min-w-0 flex-col gap-3 sm:flex-row sm:flex-wrap">
          <MetricCard value={String(total)} label="Questions asked" />
          <MetricCard value={String(answeredWithoutHuman)} label="Answered without a human" />
          <MetricCard value={String(red)} label="Sent to a human" />
          <MetricCard value={String(waiting)} label="Waiting for review" />
          <MetricCard value={String(avgCalls)} label="Model calls per question" />
        </div>

        {/* triage */}
        <section className="min-w-0 bg-white p-4 sm:p-5" style={{ border: "1px solid var(--line)", borderRadius: 14 }} aria-labelledby="triage-heading">
          <h2 id="triage-heading" className="font-serif-display section-title">
            Where questions went
          </h2>
          <div className="mt-3 min-w-0">
            <TriageBar green={direct} amber={amber} red={red} />
          </div>
        </section>

        {/* two charts: one column on 375px + 768px, two columns on 1280px */}
        <div className="grid min-w-0 grid-cols-1 gap-5 xl:grid-cols-2">
          <section className="min-w-0 bg-white p-4 sm:p-5" style={{ border: "1px solid var(--line)", borderRadius: 14 }} aria-labelledby="hist-heading">
            <h2 id="hist-heading" className="font-serif-display section-title">
              Confidence scores
            </h2>
            <p className="mt-1 text-[14px]" style={{ color: "var(--muted)" }}>
              Count of answers in each 0.1 bin. Zones show the routing thresholds.
            </p>
            <div className="mt-3 min-w-0">
              <ScoreHistogram cases={cases} />
            </div>
          </section>
          <section className="min-w-0 bg-white p-4 sm:p-5" style={{ border: "1px solid var(--line)", borderRadius: 14 }} aria-labelledby="esc-heading">
            <h2 id="esc-heading" className="font-serif-display section-title">
              Share sent to humans over time
            </h2>
            <p className="mt-1 text-[14px]" style={{ color: "var(--muted)" }}>
              Rolling share over the last 10 questions. Dashed line is the escalation limit.
            </p>
            <div className="mt-3 min-w-0">
              <EscalationLine cases={cases} limitPct={alertLimits.escPct} />
            </div>
          </section>
        </div>

        {/* review status */}
        <section className="min-w-0 bg-white p-4 sm:p-5" style={{ border: "1px solid var(--line)", borderRadius: 14 }} aria-labelledby="review-heading">
          <h2 id="review-heading" className="font-serif-display section-title">
            Review status
          </h2>
          <div className="mt-3 min-w-0">
            <ReviewStatusBar resolved={resolved} waiting={waiting} />
          </div>
        </section>

        {/* UCER empty state */}
        <section className="min-w-0 bg-white p-4 sm:p-5" style={{ border: "1px solid var(--line)", borderRadius: 14 }} aria-labelledby="ucer-heading">
          <h2 id="ucer-heading" className="font-serif-display section-title">
            Confident wrong answers stopped, with and without routing
          </h2>
          <div
            className="mt-3 min-w-0 rounded-[10px] px-4 py-6 text-center"
            style={{ background: "var(--paper)", border: "1px dashed var(--line)" }}
          >
            <p className="mx-auto max-w-[62ch] text-[15px]" style={{ color: "var(--muted)" }}>
              This chart fills in after the evaluation phase. Save the results table to
              reports/tables/main_results.csv with columns such as setup and UCER.
            </p>
          </div>
        </section>

        <div className="flex min-w-0 flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-center">
          <button
            onClick={downloadAll}
            disabled={total === 0}
            className="inline-flex items-center justify-center gap-2 rounded-[10px] px-4 text-[14px] font-semibold disabled:opacity-50"
            style={{ background: "var(--ink)", color: "#fff", minHeight: 44 }}
          >
            <Download size={16} aria-hidden="true" focusable="false" />
            Download all results (CSV)
          </button>
          <p className="text-[14px]" style={{ color: "var(--muted)" }}>
            These figures come from simulated demo traffic.
          </p>
        </div>
      </div>
    </div>
  );
}

function ReviewStatusBar({ resolved, waiting }: { resolved: number; waiting: number }) {
  const total = resolved + waiting;
  const pr = total ? (resolved / total) * 100 : 0;
  const pw = total ? (waiting / total) * 100 : 0;
  return (
    <div className="min-w-0">
      <div
        className="flex w-full min-w-0 overflow-hidden"
        style={{ height: 32, borderRadius: 8, border: "1px solid var(--line)", background: "#EEF1F3" }}
        role="img"
        aria-label={`Resolved ${resolved}, waiting ${waiting}`}
      >
        {total === 0 ? (
          <div className="flex w-full items-center justify-center px-2 text-[13px]" style={{ color: "var(--muted)" }}>
            No reviews yet
          </div>
        ) : (
          <>
            <div
              className="flex min-w-0 items-center justify-center overflow-hidden text-[13px] font-bold"
              style={{
                flexGrow: pr,
                flexShrink: 1,
                flexBasis: 0,
                minWidth: pr >= 10 ? 48 : 3,
                background: "var(--teal)",
                color: "#fff",
              }}
              aria-hidden="true"
            >
              {pr >= 16 ? `${Math.round(pr)}%` : ""}
            </div>
            <div
              className="flex min-w-0 items-center justify-center overflow-hidden text-[13px] font-bold"
              style={{
                flexGrow: pw,
                flexShrink: 1,
                flexBasis: 0,
                minWidth: pw >= 10 ? 48 : 3,
                background: "var(--amber)",
                color: "var(--ink)",
              }}
              aria-hidden="true"
            >
              {pw >= 16 ? `${Math.round(pw)}%` : ""}
            </div>
          </>
        )}
      </div>
      <div className="mt-2 flex min-w-0 flex-wrap gap-x-5 gap-y-2 text-[14px]">
        <span className="inline-flex min-h-[24px] items-center gap-2">
          <span className="inline-block h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: "var(--teal)" }} aria-hidden="true" />
          Resolved · {resolved}
        </span>
        <span className="inline-flex min-h-[24px] items-center gap-2">
          <span className="inline-block h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: "var(--amber)" }} aria-hidden="true" />
          Waiting · {waiting}
        </span>
      </div>
    </div>
  );
}
