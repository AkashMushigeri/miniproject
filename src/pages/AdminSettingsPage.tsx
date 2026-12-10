import { useCallback, useEffect, useState } from "react";
import { Activity, Cpu, Database, RefreshCw, Settings2, ShieldCheck } from "lucide-react";
import type { AppSettings, SystemStatusResponse } from "../types";
import { api, ApiError } from "../lib/api";

export default function AdminSettingsPage({
  appSettings,
  onUpdateSettings,
}: {
  appSettings: AppSettings | null;
  onUpdateSettings: (updates: Partial<AppSettings>) => Promise<void>;
}) {
  const [highTh, setHighTh] = useState(appSettings?.high_confidence_threshold ?? 0.8);
  const [lowTh, setLowTh] = useState(appSettings?.low_confidence_threshold ?? 0.5);
  const [t2Th, setT2Th] = useState(appSettings?.tier2_accept_threshold ?? 0.8);
  const [escPct, setEscPct] = useState(appSettings?.alert_esc_pct ?? 40);
  const [backlog, setBacklog] = useState(appSettings?.alert_backlog ?? 5);
  const [repeatLow, setRepeatLow] = useState(appSettings?.alert_repeat_low ?? 3);

  const [status, setStatus] = useState<SystemStatusResponse | null>(null);
  const [modelInfo, setModelInfo] = useState<Record<string, unknown> | null>(null);
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (appSettings) {
      setHighTh(appSettings.high_confidence_threshold);
      setLowTh(appSettings.low_confidence_threshold);
      setT2Th(appSettings.tier2_accept_threshold);
      setEscPct(appSettings.alert_esc_pct);
      setBacklog(appSettings.alert_backlog);
      setRepeatLow(appSettings.alert_repeat_low);
    }
  }, [appSettings]);

  const loadDiagnostics = useCallback(async () => {
    try {
      const [st, mi] = await Promise.all([api.adminSystemStatus(), api.modelInfo()]);
      setStatus(st);
      setModelInfo(mi);
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Failed to load system status.");
    }
  }, []);

  useEffect(() => {
    loadDiagnostics();
  }, [loadDiagnostics]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setMsg(null);
    setErr(null);
    setSaving(true);
    try {
      await onUpdateSettings({
        high_confidence_threshold: highTh,
        low_confidence_threshold: lowTh,
        tier2_accept_threshold: t2Th,
        alert_esc_pct: escPct,
        alert_backlog: backlog,
        alert_repeat_low: repeatLow,
      });
      setMsg("System confidence thresholds and alert limits saved persistently.");
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : "Failed to update settings.");
    } finally {
      setSaving(false);
    }
  };

  const t1 = modelInfo?.tier1 as Record<string, unknown> | null | undefined;
  const t2 = modelInfo?.tier2 as Record<string, unknown> | null | undefined;

  return (
    <div className="mx-auto w-full min-w-0" style={{ maxWidth: 1180 }}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="font-serif-display page-title">Admin · System Settings</h1>
          <p className="mt-2 max-w-[66ch] text-[16px]" style={{ color: "var(--muted)" }}>
            Configure intelligent routing confidence thresholds, inspect ML model metadata, and monitor backend and database health.
          </p>
        </div>
        <button
          type="button"
          onClick={loadDiagnostics}
          className="inline-flex items-center gap-2 rounded-[10px] px-3.5 text-[14px] font-semibold"
          style={{ background: "#fff", color: "var(--ink)", border: "1px solid var(--line)", minHeight: 44 }}
        >
          <RefreshCw size={15} aria-hidden="true" />
          Check Status
        </button>
      </div>

      <div className="mt-[26px] flex flex-col gap-6">
        {msg && (
          <div className="rounded-[10px] px-4 py-3 text-[14px] font-medium" style={{ background: "var(--green-tint)", border: "1px solid var(--green)" }} role="status">
            {msg}
          </div>
        )}
        {err && (
          <div className="rounded-[10px] px-4 py-3 text-[14px]" style={{ background: "var(--red-tint)", border: "1px solid var(--red)" }} role="alert">
            {err}
          </div>
        )}

        {/* Confidence Thresholds */}
        <section className="bg-white p-5" style={{ border: "1px solid var(--line)", borderRadius: 14 }}>
          <h2 className="font-serif-display section-title inline-flex items-center gap-2">
            <Settings2 size={20} aria-hidden="true" />
            Routing Confidence Thresholds &amp; Alert Limits
          </h2>
          <form onSubmit={handleSave} className="mt-4 flex flex-col gap-4">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
              <label className="text-[14px]" style={{ color: "var(--ink)" }}>
                Tier 1 Direct Threshold (GREEN ≥)
                <input
                  type="number"
                  step="0.01"
                  min="0.50"
                  max="0.99"
                  value={highTh}
                  onChange={(e) => setHighTh(Number(e.target.value))}
                  className="mt-1 w-full rounded-[10px] px-3 text-[14px]"
                  style={{ border: "1px solid var(--line)", background: "var(--paper)" }}
                />
              </label>
              <label className="text-[14px]" style={{ color: "var(--ink)" }}>
                Human Escalation Threshold (RED &lt;)
                <input
                  type="number"
                  step="0.01"
                  min="0.05"
                  max="0.79"
                  value={lowTh}
                  onChange={(e) => setLowTh(Number(e.target.value))}
                  className="mt-1 w-full rounded-[10px] px-3 text-[14px]"
                  style={{ border: "1px solid var(--line)", background: "var(--paper)" }}
                />
              </label>
              <label className="text-[14px]" style={{ color: "var(--ink)" }}>
                Tier 2 Accept Threshold (≥)
                <input
                  type="number"
                  step="0.01"
                  min="0.50"
                  max="0.99"
                  value={t2Th}
                  onChange={(e) => setT2Th(Number(e.target.value))}
                  className="mt-1 w-full rounded-[10px] px-3 text-[14px]"
                  style={{ border: "1px solid var(--line)", background: "var(--paper)" }}
                />
              </label>
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
              <label className="text-[14px]" style={{ color: "var(--ink)" }}>
                Alert Escalation Rate (%)
                <input
                  type="number"
                  min="1"
                  max="100"
                  value={escPct}
                  onChange={(e) => setEscPct(Number(e.target.value))}
                  className="mt-1 w-full rounded-[10px] px-3 text-[14px]"
                  style={{ border: "1px solid var(--line)", background: "var(--paper)" }}
                />
              </label>
              <label className="text-[14px]" style={{ color: "var(--ink)" }}>
                Alert Review Backlog Limit
                <input
                  type="number"
                  min="1"
                  max="100"
                  value={backlog}
                  onChange={(e) => setBacklog(Number(e.target.value))}
                  className="mt-1 w-full rounded-[10px] px-3 text-[14px]"
                  style={{ border: "1px solid var(--line)", background: "var(--paper)" }}
                />
              </label>
              <label className="text-[14px]" style={{ color: "var(--ink)" }}>
                Repeated Low-Confidence Limit
                <input
                  type="number"
                  min="1"
                  max="20"
                  value={repeatLow}
                  onChange={(e) => setRepeatLow(Number(e.target.value))}
                  className="mt-1 w-full rounded-[10px] px-3 text-[14px]"
                  style={{ border: "1px solid var(--line)", background: "var(--paper)" }}
                />
              </label>
            </div>

            <div>
              <button
                type="submit"
                disabled={saving}
                className="rounded-[10px] px-5 text-[14px] font-semibold disabled:opacity-60"
                style={{ background: "var(--teal)", color: "#fff", minHeight: 44 }}
              >
                {saving ? "Saving…" : "Save Threshold Settings"}
              </button>
            </div>
          </form>
        </section>

        {/* Backend, Database & Security Status */}
        {status && (
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
            <section className="bg-white p-5" style={{ border: "1px solid var(--line)", borderRadius: 14 }}>
              <h2 className="font-serif-display section-title inline-flex items-center gap-2">
                <Database size={20} aria-hidden="true" />
                Backend &amp; Database Status
              </h2>
              <dl className="mt-4 space-y-2 text-[14px]">
                <div className="flex justify-between border-b pb-1.5" style={{ borderColor: "#EAF0F4" }}>
                  <dt style={{ color: "var(--muted)" }}>Service</dt>
                  <dd className="font-semibold">{status.service}</dd>
                </div>
                <div className="flex justify-between border-b pb-1.5" style={{ borderColor: "#EAF0F4" }}>
                  <dt style={{ color: "var(--muted)" }}>Environment</dt>
                  <dd className="font-semibold uppercase">{status.app_env}</dd>
                </div>
                <div className="flex justify-between border-b pb-1.5" style={{ borderColor: "#EAF0F4" }}>
                  <dt style={{ color: "var(--muted)" }}>Database Connection</dt>
                  <dd className="font-semibold" style={{ color: status.database.connected ? "var(--green)" : "var(--red)" }}>
                    {status.database.connected ? `Connected (${status.database.dialect})` : "Disconnected"}
                  </dd>
                </div>
                <div className="flex justify-between border-b pb-1.5" style={{ borderColor: "#EAF0F4" }}>
                  <dt style={{ color: "var(--muted)" }}>Schema Version</dt>
                  <dd className="font-semibold">{status.schema_version}</dd>
                </div>
                <div className="flex justify-between">
                  <dt style={{ color: "var(--muted)" }}>Audit Logs / Revoked JWTs</dt>
                  <dd className="font-semibold">
                    {status.security.audit_logs_count} logs · {status.security.revoked_tokens_count} revoked tokens
                  </dd>
                </div>
              </dl>
              {status.security.using_default_dev_jwt_secret && (
                <div
                  className="mt-4 flex items-start gap-2 rounded-[10px] p-3 text-[13px]"
                  style={{ background: "var(--amber-tint)", border: "1px solid var(--amber)", color: "var(--ink)" }}
                >
                  <ShieldCheck size={16} className="mt-0.5 shrink-0" />
                  <span>
                    Development default JWT secret is active. Configure a strong <code>JWT_SECRET_KEY</code> in production.
                  </span>
                </div>
              )}
            </section>

            {/* ML Model Information */}
            <section className="bg-white p-5" style={{ border: "1px solid var(--line)", borderRadius: 14 }}>
              <h2 className="font-serif-display section-title inline-flex items-center gap-2">
                <Cpu size={20} aria-hidden="true" />
                ML Model Information
              </h2>
              <dl className="mt-4 space-y-2 text-[14px]">
                <div className="flex justify-between border-b pb-1.5" style={{ borderColor: "#EAF0F4" }}>
                  <dt style={{ color: "var(--muted)" }}>Bundle Status</dt>
                  <dd className="inline-flex items-center gap-1 font-semibold" style={{ color: status.ml_models.loaded ? "var(--green)" : "var(--red)" }}>
                    <Activity size={14} /> {status.ml_models.loaded ? "Loaded & Ready" : "Not Loaded"}
                  </dd>
                </div>
                <div className="flex justify-between border-b pb-1.5" style={{ borderColor: "#EAF0F4" }}>
                  <dt style={{ color: "var(--muted)" }}>Local KB Documents</dt>
                  <dd className="font-semibold">{status.ml_models.kb_documents.toLocaleString()}</dd>
                </div>
                <div className="flex justify-between border-b pb-1.5" style={{ borderColor: "#EAF0F4" }}>
                  <dt style={{ color: "var(--muted)" }}>Tier 1 Model</dt>
                  <dd className="font-semibold">{String(t1?.model_name ?? status.ml_models.tier1_model ?? "—")}</dd>
                </div>
                <div className="flex justify-between border-b pb-1.5" style={{ borderColor: "#EAF0F4" }}>
                  <dt style={{ color: "var(--muted)" }}>Tier 2 Verifier</dt>
                  <dd className="font-semibold">{String(t2?.model_name ?? status.ml_models.tier2_model ?? "—")}</dd>
                </div>
                <div className="flex justify-between border-b pb-1.5" style={{ borderColor: "#EAF0F4" }}>
                  <dt style={{ color: "var(--muted)" }}>Probability Calibration</dt>
                  <dd className="font-semibold">{status.ml_models.calibrated ? "Isotonic Calibrator Active" : "Uncalibrated"}</dd>
                </div>
                <div className="flex justify-between">
                  <dt style={{ color: "var(--muted)" }}>External AI Grounding</dt>
                  <dd className="font-semibold">{modelInfo?.external_ai_enabled ? "Enabled" : "Disabled (100% Local)"}</dd>
                </div>
              </dl>
            </section>
          </div>
        )}
      </div>
    </div>
  );
}
