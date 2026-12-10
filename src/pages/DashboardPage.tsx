import { useEffect, useState } from "react";
import { Download, CheckCircle2, Settings2, Users } from "lucide-react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Legend,
} from "recharts";
import type {
  AppSettings,
  AuthUser,
  Case,
  ModelMetricsResponse,
  UserRole,
} from "../types";
import MetricCard from "../components/MetricCard";
import TriageBar from "../components/TriageBar";
import AlertBanner from "../components/AlertBanner";
import { ScoreHistogram, EscalationLine } from "../components/Charts";
import { api, ApiError } from "../lib/api";

interface DashboardProps {
  user: AuthUser;
  cases: Case[];
  alertLimits: { escPct: number; backlog: number; repeatLow: number };
  appSettings: AppSettings | null;
  onUpdateSettings: (updates: Partial<AppSettings>) => Promise<void>;
}

export default function DashboardPage({
  user,
  cases,
  alertLimits,
  appSettings,
  onUpdateSettings,
}: DashboardProps) {
  const [metrics, setMetrics] = useState<ModelMetricsResponse | null>(null);
  const [exportErr, setExportErr] = useState<string | null>(null);
  const [users, setUsers] = useState<AuthUser[]>([]);
  const [highTh, setHighTh] = useState(appSettings?.high_confidence_threshold ?? 0.8);
  const [lowTh, setLowTh] = useState(appSettings?.low_confidence_threshold ?? 0.5);
  const [t2Th, setT2Th] = useState(appSettings?.tier2_accept_threshold ?? 0.8);
  const [settingsMsg, setSettingsMsg] = useState<string | null>(null);

  useEffect(() => {
    api.modelMetrics().then(setMetrics).catch(() => setMetrics({ available: false }));
    if (user.role === "ADMIN") {
      api.listUsers().then(setUsers).catch(() => setUsers([]));
    }
  }, [user.role]);

  useEffect(() => {
    if (appSettings) {
      setHighTh(appSettings.high_confidence_threshold);
      setLowTh(appSettings.low_confidence_threshold);
      setT2Th(appSettings.tier2_accept_threshold);
    }
  }, [appSettings]);

  const total = cases.length;
  const direct = cases.filter((c) => c.route === "direct").length;
  const tier2 = cases.filter((c) => c.route === "tier2").length;
  const human = cases.filter((c) => c.route === "human").length;
  const waiting = cases.filter((c) => c.status === "pending" || c.status === "under_review").length;
  const resolved = cases.filter((c) => c.status === "resolved").length;
  const answeredWithoutHuman = cases.filter((c) => c.status !== "pending" && c.route !== "human").length;
  const avgCalls = total ? (cases.reduce((s, c) => s + c.calls, 0) / total).toFixed(2) : "—";
  const avgLatency = total
    ? `${Math.round(cases.reduce((s, c) => s + (c.latency_ms ?? 0), 0) / total)} ms`
    : "—";
  const avgConf = total ? (cases.reduce((s, c) => s + c.score, 0) / total).toFixed(2) : "—";

  // Subject breakdown
  const subjectStats = Object.values(
    cases.reduce<Record<string, { subject: string; total: number; direct: number; tier2: number; human: number; sum: number }>>(
      (acc, c) => {
        const cur = acc[c.subject] ?? { subject: c.subject, total: 0, direct: 0, tier2: 0, human: 0, sum: 0 };
        cur.total += 1;
        cur[c.route] += 1;
        cur.sum += c.score;
        acc[c.subject] = cur;
        return acc;
      },
      {}
    )
  );

  // Live alerts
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
  const bySubjectLow: Record<string, number> = {};
  cases.forEach((c) => {
    if (c.score < 0.5) bySubjectLow[c.subject] = (bySubjectLow[c.subject] || 0) + 1;
  });
  Object.entries(bySubjectLow).forEach(([subj, n]) => {
    if (n >= alertLimits.repeatLow && alertLimits.repeatLow > 0) {
      alerts.push(
        `${n} low-confidence answers (below 0.50) in ${subj}. Review the subject for unclear questions.`
      );
    }
  });

  const handleExport = async () => {
    setExportErr(null);
    try {
      await api.downloadExportCsv();
    } catch (e) {
      setExportErr(e instanceof ApiError ? e.message : "CSV export failed.");
    }
  };

  const handleSaveThresholds = async (e: React.FormEvent) => {
    e.preventDefault();
    setSettingsMsg(null);
    try {
      await onUpdateSettings({
        high_confidence_threshold: highTh,
        low_confidence_threshold: lowTh,
        tier2_accept_threshold: t2Th,
      });
      setSettingsMsg("Routing thresholds saved persistently.");
    } catch (err) {
      setSettingsMsg(err instanceof ApiError ? err.message : "Failed to save settings.");
    }
  };

  const handleRoleChange = async (userId: number, role: UserRole) => {
    try {
      const updated = await api.updateUserRole(userId, role);
      setUsers((prev) => prev.map((u) => (u.id === userId ? updated : u)));
    } catch {
      /* ignore */
    }
  };

  const benchmarkChartData =
    metrics?.available && metrics.main_results
      ? metrics.main_results
          .filter((r) => r.dataset === "MedMCQA-HeldOut")
          .map((r) => ({
            setup: r.setup,
            accuracy_released_pct: Number((r.accuracy_released * 100).toFixed(1)),
            ucer_pct: Number((r.UCER * 100).toFixed(1)),
            coverage_pct: Number((r.coverage * 100).toFixed(1)),
          }))
      : [];

  return (
    <div className="mx-auto w-full min-w-0" style={{ maxWidth: 1180 }}>
      <h1 className="font-serif-display page-title">
        Dashboard
      </h1>
      <p className="mt-2 max-w-[66ch] text-[16px]" style={{ color: "var(--muted)" }}>
        {user.role === "USER"
          ? "Your personal live query routing activity, separated from offline held-out model benchmarks."
          : "Aggregate live application activity stored in the database, separated from offline held-out model benchmarks."}
      </p>

      <div className="mt-[28px] flex min-w-0 flex-col gap-5">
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

        <div className="flex min-w-0 flex-col gap-3 sm:flex-row sm:flex-wrap">
          <MetricCard value={String(total)} label="Questions asked (live)" />
          <MetricCard value={String(answeredWithoutHuman)} label="Answered without human" />
          <MetricCard value={String(human)} label="Escalated to human" />
          <MetricCard value={String(waiting)} label="Pending reviews" />
          <MetricCard value={avgConf} label="Average confidence" />
          <MetricCard value={avgLatency} label="Average latency" />
          <MetricCard value={String(avgCalls)} label="Model calls / query" />
        </div>

        <section className="min-w-0 bg-white p-4 sm:p-5" style={{ border: "1px solid var(--line)", borderRadius: 14 }} aria-labelledby="triage-heading">
          <h2 id="triage-heading" className="font-serif-display section-title">
            Live routing distribution
          </h2>
          <div className="mt-3 min-w-0">
            <TriageBar green={direct} amber={tier2} red={human} />
          </div>
        </section>

        <div className="grid min-w-0 grid-cols-1 gap-5 xl:grid-cols-2">
          <section className="min-w-0 bg-white p-4 sm:p-5" style={{ border: "1px solid var(--line)", borderRadius: 14 }} aria-labelledby="hist-heading">
            <h2 id="hist-heading" className="font-serif-display section-title">
              Live confidence scores
            </h2>
            <p className="mt-1 text-[14px]" style={{ color: "var(--muted)" }}>
              Count of live queries in each 0.1 bin. Zones reflect active thresholds.
            </p>
            <div className="mt-3 min-w-0">
              <ScoreHistogram cases={cases} />
            </div>
          </section>
          <section className="min-w-0 bg-white p-4 sm:p-5" style={{ border: "1px solid var(--line)", borderRadius: 14 }} aria-labelledby="esc-heading">
            <h2 id="esc-heading" className="font-serif-display section-title">
              Share escalated over time
            </h2>
            <p className="mt-1 text-[14px]" style={{ color: "var(--muted)" }}>
              Rolling share over the last 10 live queries. Dashed line is the escalation limit.
            </p>
            <div className="mt-3 min-w-0">
              <EscalationLine cases={cases} limitPct={alertLimits.escPct} />
            </div>
          </section>
        </div>

        <section className="min-w-0 bg-white p-4 sm:p-5" style={{ border: "1px solid var(--line)", borderRadius: 14 }} aria-labelledby="review-heading">
          <h2 id="review-heading" className="font-serif-display section-title">
            Review status (live)
          </h2>
          <div className="mt-3 min-w-0">
            <ReviewStatusBar resolved={resolved} waiting={waiting} />
          </div>
        </section>

        {subjectStats.length > 0 && (
          <section className="table-scroll min-w-0 bg-white p-4 sm:p-5" style={{ border: "1px solid var(--line)", borderRadius: 14 }}>
            <h2 className="font-serif-display section-title">Subject-wise live breakdown</h2>
            <table className="mt-3 w-full min-w-[560px] text-left text-[14px]">
              <thead>
                <tr style={{ borderBottom: "1px solid var(--line)", color: "var(--muted)" }}>
                  <th className="py-2 pr-4">Subject</th>
                  <th className="py-2 pr-4">Total</th>
                  <th className="py-2 pr-4">Direct</th>
                  <th className="py-2 pr-4">Tier 2</th>
                  <th className="py-2 pr-4">Human</th>
                  <th className="py-2">Avg score</th>
                </tr>
              </thead>
              <tbody>
                {subjectStats.map((s) => (
                  <tr key={s.subject} style={{ borderBottom: "1px solid #EAF0F4" }}>
                    <td className="py-2 pr-4 font-medium">{s.subject}</td>
                    <td className="py-2 pr-4">{s.total}</td>
                    <td className="py-2 pr-4">{s.direct}</td>
                    <td className="py-2 pr-4">{s.tier2}</td>
                    <td className="py-2 pr-4">{s.human}</td>
                    <td className="py-2">{(s.sum / s.total).toFixed(2)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        )}

        {/* Offline Held-Out Benchmark Evaluation */}
        <section className="min-w-0 bg-white p-4 sm:p-5" style={{ border: "1px solid var(--line)", borderRadius: 14 }} aria-labelledby="ucer-heading">
          <h2 id="ucer-heading" className="font-serif-display section-title">
            Offline benchmark evaluation (held-out MedMCQA &amp; MedQA)
          </h2>
          <p className="mt-1 text-[14px]" style={{ color: "var(--muted)" }}>
            Measured offline on held-out test splits from <code>reports/tables/main_results.csv</code> (separate from live traffic).
          </p>

          {benchmarkChartData.length > 0 ? (
            <>
              <div className="mt-4 h-[260px] w-full min-w-0">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={benchmarkChartData} margin={{ top: 10, right: 16, left: -12, bottom: 5 }}>
                    <CartesianGrid stroke="#E1E9EE" vertical={false} />
                    <XAxis dataKey="setup" tick={{ fontSize: 11 }} />
                    <YAxis domain={[0, 100]} tickFormatter={(v) => `${v}%`} />
                    <Tooltip formatter={(val) => `${val}%`} />
                    <Legend />
                    <Bar dataKey="accuracy_released_pct" name="Accuracy (released %)" fill="#0E7C86" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="coverage_pct" name="Coverage (%)" fill="#1F9D6B" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="ucer_pct" name="High-conf error rate (UCER %)" fill="#D6453D" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
              {metrics?.ucer_definition && (
                <p className="mt-2 text-[12px]" style={{ color: "var(--muted)" }}>
                  UCER definition: {metrics.ucer_definition}
                </p>
              )}
              {metrics?.pubmedqa_test && (
                <p className="mt-1 text-[13px]" style={{ color: "var(--ink)" }}>
                  PubMedQA held-out (n={metrics.pubmedqa_test.n_test}): accuracy {(metrics.pubmedqa_test.accuracy * 100).toFixed(1)}%, macro-F1 {(metrics.pubmedqa_test.macro_f1 * 100).toFixed(1)}%.
                </p>
              )}
            </>
          ) : (
            <div
              className="mt-3 min-w-0 rounded-[10px] px-4 py-6 text-center"
              style={{ background: "var(--paper)", border: "1px dashed var(--line)" }}
            >
              <p className="mx-auto max-w-[62ch] text-[15px]" style={{ color: "var(--muted)" }}>
                Evaluation report not found yet. Run <code>python -m ml.evaluate</code> to populate benchmark charts.
              </p>
            </div>
          )}
        </section>

        {user.role === "ADMIN" && (
          <div className="grid min-w-0 grid-cols-1 gap-5 xl:grid-cols-2">
            <section className="min-w-0 bg-white p-4 sm:p-5" style={{ border: "1px solid var(--line)", borderRadius: 14 }}>
              <h2 className="font-serif-display section-title inline-flex items-center gap-2">
                <Settings2 size={20} aria-hidden="true" />
                Admin · Routing thresholds
              </h2>
              <form onSubmit={handleSaveThresholds} className="mt-3 flex flex-col gap-3">
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                  <label className="text-[13px]" style={{ color: "var(--muted)" }}>
                    High (GREEN ≥)
                    <input
                      type="number"
                      step="0.01"
                      min="0.50"
                      max="0.99"
                      value={highTh}
                      onChange={(e) => setHighTh(Number(e.target.value))}
                      className="mt-1 w-full rounded-[8px] px-2.5 text-[14px]"
                      style={{ border: "1px solid var(--line)", color: "var(--ink)" }}
                    />
                  </label>
                  <label className="text-[13px]" style={{ color: "var(--muted)" }}>
                    Low (RED &lt;)
                    <input
                      type="number"
                      step="0.01"
                      min="0.05"
                      max="0.79"
                      value={lowTh}
                      onChange={(e) => setLowTh(Number(e.target.value))}
                      className="mt-1 w-full rounded-[8px] px-2.5 text-[14px]"
                      style={{ border: "1px solid var(--line)", color: "var(--ink)" }}
                    />
                  </label>
                  <label className="text-[13px]" style={{ color: "var(--muted)" }}>
                    Tier 2 accept (≥)
                    <input
                      type="number"
                      step="0.01"
                      min="0.50"
                      max="0.99"
                      value={t2Th}
                      onChange={(e) => setT2Th(Number(e.target.value))}
                      className="mt-1 w-full rounded-[8px] px-2.5 text-[14px]"
                      style={{ border: "1px solid var(--line)", color: "var(--ink)" }}
                    />
                  </label>
                </div>
                <div className="flex flex-wrap items-center gap-3">
                  <button
                    type="submit"
                    className="rounded-[10px] px-4 text-[14px] font-semibold"
                    style={{ background: "var(--teal)", color: "#fff", minHeight: 44 }}
                  >
                    Save thresholds
                  </button>
                  {settingsMsg && (
                    <span className="text-[13px]" style={{ color: "var(--ink)" }}>
                      {settingsMsg}
                    </span>
                  )}
                </div>
              </form>
            </section>

            <section className="table-scroll min-w-0 bg-white p-4 sm:p-5" style={{ border: "1px solid var(--line)", borderRadius: 14 }}>
              <h2 className="font-serif-display section-title inline-flex items-center gap-2">
                <Users size={20} aria-hidden="true" />
                Admin · User roles
              </h2>
              <table className="mt-3 w-full min-w-[420px] text-left text-[13px]">
                <thead>
                  <tr style={{ borderBottom: "1px solid var(--line)", color: "var(--muted)" }}>
                    <th className="py-2 pr-3">Name</th>
                    <th className="py-2 pr-3">Email</th>
                    <th className="py-2">Role</th>
                  </tr>
                </thead>
                <tbody>
                  {users.map((u) => (
                    <tr key={u.id} style={{ borderBottom: "1px solid #EAF0F4" }}>
                      <td className="py-2 pr-3 font-medium">{u.name}</td>
                      <td className="py-2 pr-3" style={{ color: "var(--muted)" }}>{u.email}</td>
                      <td className="py-2">
                        <select
                          aria-label={`Role for ${u.email}`}
                          value={u.role}
                          onChange={(e) => handleRoleChange(u.id, e.target.value as UserRole)}
                          className="rounded-[8px] px-2 text-[13px]"
                          style={{ border: "1px solid var(--line)", minHeight: 36 }}
                        >
                          <option value="USER">USER</option>
                          <option value="REVIEWER">REVIEWER</option>
                          <option value="ADMIN">ADMIN</option>
                        </select>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          </div>
        )}

        <div className="flex min-w-0 flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-center">
          <button
            onClick={handleExport}
            disabled={total === 0}
            className="inline-flex items-center justify-center gap-2 rounded-[10px] px-4 text-[14px] font-semibold disabled:opacity-50"
            style={{ background: "var(--ink)", color: "#fff", minHeight: 44 }}
          >
            <Download size={16} aria-hidden="true" focusable="false" />
            Download results (CSV)
          </button>
          <p className="text-[14px]" style={{ color: "var(--muted)" }}>
            Live metrics originate strictly from persistent database records. CSV exports are formula-injection sanitized.
          </p>
          {exportErr && (
            <p className="text-[14px]" style={{ color: "var(--red)" }}>
              {exportErr}
            </p>
          )}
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
