import { useCallback, useEffect, useState } from "react";
import { Download, RefreshCw } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { AdminAnalyticsResponse, ModelMetricsResponse } from "../types";
import { api, ApiError } from "../lib/api";
import MetricCard from "../components/MetricCard";
import TriageBar from "../components/TriageBar";

export default function AdminDashboardPage() {
  const [analytics, setAnalytics] = useState<AdminAnalyticsResponse | null>(null);
  const [metrics, setMetrics] = useState<ModelMetricsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      const [ana, met] = await Promise.all([
        api.adminAnalytics(),
        api.modelMetrics().catch(() => ({ available: false } as ModelMetricsResponse)),
      ]);
      setAnalytics(ana);
      setMetrics(met);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load admin analytics.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleExport = async () => {
    try {
      await api.downloadExportCsv();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to export CSV.");
    }
  };

  return (
    <div className="mx-auto w-full min-w-0" style={{ maxWidth: 1180 }}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="font-serif-display page-title">Admin · System Analytics</h1>
          <p className="mt-2 max-w-[66ch] text-[16px]" style={{ color: "var(--muted)" }}>
            Platform-wide metrics across all users, routing tiers, confidence distributions, human reviews, and daily/monthly usage.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => {
              setLoading(true);
              load();
            }}
            className="inline-flex items-center gap-2 rounded-[10px] px-3.5 text-[14px] font-semibold"
            style={{ background: "#fff", color: "var(--ink)", border: "1px solid var(--line)", minHeight: 44 }}
          >
            <RefreshCw size={15} className={loading ? "animate-spin" : ""} aria-hidden="true" />
            Refresh
          </button>
          <button
            type="button"
            onClick={handleExport}
            disabled={!analytics || analytics.questions.total === 0}
            className="inline-flex items-center gap-2 rounded-[10px] px-4 text-[14px] font-semibold disabled:opacity-50"
            style={{ background: "var(--ink)", color: "#fff", minHeight: 44 }}
          >
            <Download size={15} aria-hidden="true" />
            Export Cases CSV
          </button>
        </div>
      </div>

      {error && (
        <div
          className="mt-5 rounded-[10px] px-4 py-3 text-[14px]"
          style={{ background: "var(--red-tint)", border: "1px solid var(--red)", color: "var(--ink)" }}
          role="alert"
        >
          {error}
        </div>
      )}

      {analytics && (
        <div className="mt-[26px] flex flex-col gap-6">
          {/* Top-level KPIs */}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <MetricCard
              value={String(analytics.users.total)}
              label={`Total users (${analytics.users.by_role.USER} USER · ${analytics.users.by_role.REVIEWER} REV · ${analytics.users.by_role.ADMIN} ADM)`}
            />
            <MetricCard value={String(analytics.questions.total)} label="Total questions submitted" />
            <MetricCard value={String(analytics.reviews.total_pending)} label={`Pending reviews (${analytics.reviews.under_review} under review)`} />
            <MetricCard value={String(analytics.reviews.total_completed)} label="Completed reviews" />
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <MetricCard value={String(analytics.reviews.approved)} label="Approved cases" />
            <MetricCard value={String(analytics.reviews.corrected)} label="Corrected cases" />
            <MetricCard value={String(analytics.reviews.rejected)} label="Rejected cases" />
            <MetricCard value={analytics.questions.average_confidence.toFixed(2)} label="Average Tier 1 confidence" />
          </div>

          {/* Tier 1, 2, 3 Routing */}
          <section className="bg-white p-5" style={{ border: "1px solid var(--line)", borderRadius: 14 }}>
            <h2 className="font-serif-display section-title">Tier 1, Tier 2 &amp; Tier 3 Routing Statistics</h2>
            <div className="mt-3">
              <TriageBar
                green={analytics.questions.tier1_direct}
                amber={analytics.questions.tier2_verified}
                red={analytics.questions.tier3_human}
              />
            </div>
            <div className="mt-3 flex flex-wrap gap-4 text-[13px]" style={{ color: "var(--muted)" }}>
              <span>Tier 1 Direct: {analytics.questions.tier1_direct}</span>
              <span>Tier 2 Verified: {analytics.questions.tier2_verified}</span>
              <span>Tier 3 Human Review: {analytics.questions.tier3_human}</span>
              <span>Safety Risk Flagged: {analytics.questions.risk_flagged}</span>
            </div>
          </section>

          {/* Confidence Distribution & Daily Usage */}
          <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
            <section className="bg-white p-5" style={{ border: "1px solid var(--line)", borderRadius: 14 }}>
              <h2 className="font-serif-display section-title">Confidence Score Distribution</h2>
              <p className="mt-1 text-[13px]" style={{ color: "var(--muted)" }}>
                Distribution of live queries across 0.1 confidence bins.
              </p>
              <div className="mt-4 h-[250px] w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={analytics.confidence_histogram} margin={{ top: 8, right: 10, left: -16, bottom: 0 }}>
                    <CartesianGrid stroke="#E1E9EE" vertical={false} />
                    <XAxis dataKey="bin" tick={{ fontSize: 11 }} />
                    <YAxis allowDecimals={false} />
                    <Tooltip />
                    <Bar dataKey="count" name="Questions" fill="#0E7C86" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </section>

            <section className="bg-white p-5" style={{ border: "1px solid var(--line)", borderRadius: 14 }}>
              <h2 className="font-serif-display section-title">Daily Usage Statistics</h2>
              <p className="mt-1 text-[13px]" style={{ color: "var(--muted)" }}>
                Daily question volume by routing tier (last 30 active days).
              </p>
              <div className="mt-4 h-[250px] w-full">
                {analytics.daily_usage.length === 0 ? (
                  <div className="flex h-full items-center justify-center text-[14px]" style={{ color: "var(--muted)" }}>
                    No daily traffic recorded yet.
                  </div>
                ) : (
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={analytics.daily_usage} margin={{ top: 8, right: 10, left: -16, bottom: 0 }}>
                      <CartesianGrid stroke="#E1E9EE" vertical={false} />
                      <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                      <YAxis allowDecimals={false} />
                      <Tooltip />
                      <Legend />
                      <Bar dataKey="direct" name="Tier 1" stackId="a" fill="#1F9D6B" />
                      <Bar dataKey="tier2" name="Tier 2" stackId="a" fill="#E0A100" />
                      <Bar dataKey="human" name="Tier 3" stackId="a" fill="#D6453D" />
                    </BarChart>
                  </ResponsiveContainer>
                )}
              </div>
            </section>
          </div>

          {/* Monthly Usage & Subject Breakdown */}
          <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
            <section className="bg-white p-5" style={{ border: "1px solid var(--line)", borderRadius: 14 }}>
              <h2 className="font-serif-display section-title">Monthly Usage Statistics</h2>
              <div className="mt-4 h-[240px] w-full">
                {analytics.monthly_usage.length === 0 ? (
                  <div className="flex h-full items-center justify-center text-[14px]" style={{ color: "var(--muted)" }}>
                    No monthly traffic recorded yet.
                  </div>
                ) : (
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={analytics.monthly_usage} margin={{ top: 8, right: 10, left: -16, bottom: 0 }}>
                      <CartesianGrid stroke="#E1E9EE" vertical={false} />
                      <XAxis dataKey="month" tick={{ fontSize: 11 }} />
                      <YAxis allowDecimals={false} />
                      <Tooltip />
                      <Legend />
                      <Bar dataKey="direct" name="Tier 1" fill="#1F9D6B" radius={[3, 3, 0, 0]} />
                      <Bar dataKey="tier2" name="Tier 2" fill="#E0A100" radius={[3, 3, 0, 0]} />
                      <Bar dataKey="human" name="Tier 3" fill="#D6453D" radius={[3, 3, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                )}
              </div>
            </section>

            <section className="table-scroll bg-white p-5" style={{ border: "1px solid var(--line)", borderRadius: 14 }}>
              <h2 className="font-serif-display section-title">Subject-wise Live Traffic</h2>
              {analytics.subject_breakdown.length === 0 ? (
                <p className="mt-4 text-[14px]" style={{ color: "var(--muted)" }}>
                  No live questions submitted yet.
                </p>
              ) : (
                <table className="mt-3 w-full min-w-[460px] text-left text-[14px]">
                  <thead>
                    <tr style={{ borderBottom: "1px solid var(--line)", color: "var(--muted)" }}>
                      <th className="py-2 pr-3">Subject</th>
                      <th className="py-2 pr-3">Total</th>
                      <th className="py-2 pr-3">Tier 1</th>
                      <th className="py-2 pr-3">Tier 2</th>
                      <th className="py-2 pr-3">Tier 3</th>
                      <th className="py-2">Avg Conf</th>
                    </tr>
                  </thead>
                  <tbody>
                    {analytics.subject_breakdown.map((s) => (
                      <tr key={s.subject} style={{ borderBottom: "1px solid #EAF0F4" }}>
                        <td className="py-2 pr-3 font-medium">{s.subject}</td>
                        <td className="py-2 pr-3">{s.total}</td>
                        <td className="py-2 pr-3">{s.direct}</td>
                        <td className="py-2 pr-3">{s.tier2}</td>
                        <td className="py-2 pr-3">{s.human}</td>
                        <td className="py-2">{s.avg_score.toFixed(2)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </section>
          </div>

          {metrics?.available && metrics.main_results && (
            <section className="table-scroll bg-white p-5" style={{ border: "1px solid var(--line)", borderRadius: 14 }}>
              <h2 className="font-serif-display section-title">Offline Held-Out Model Benchmark Summary</h2>
              <p className="mt-1 text-[13px]" style={{ color: "var(--muted)" }}>
                Reference metrics from <code>reports/metrics.json</code> (separate from live database traffic).
              </p>
              <table className="mt-3 w-full min-w-[680px] text-left text-[13px]">
                <thead>
                  <tr style={{ borderBottom: "1px solid var(--line)", color: "var(--muted)" }}>
                    <th className="py-2 pr-3">Dataset</th>
                    <th className="py-2 pr-3">Setup</th>
                    <th className="py-2 pr-3">Released Acc</th>
                    <th className="py-2 pr-3">Coverage</th>
                    <th className="py-2 pr-3">UCER</th>
                    <th className="py-2">Avg Latency</th>
                  </tr>
                </thead>
                <tbody>
                  {metrics.main_results.map((r, i) => (
                    <tr key={i} style={{ borderBottom: "1px solid #EAF0F4" }}>
                      <td className="py-2 pr-3 font-medium">{r.dataset}</td>
                      <td className="py-2 pr-3">{r.setup}</td>
                      <td className="py-2 pr-3">{(r.accuracy_released * 100).toFixed(1)}%</td>
                      <td className="py-2 pr-3">{(r.coverage * 100).toFixed(1)}%</td>
                      <td className="py-2 pr-3">{(r.UCER * 100).toFixed(2)}%</td>
                      <td className="py-2">{r.avg_latency_ms.toFixed(1)} ms</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          )}
        </div>
      )}
    </div>
  );
}
