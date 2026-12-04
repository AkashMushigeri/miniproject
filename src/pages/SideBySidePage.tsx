import { useState } from "react";
import { GitCompareArrows, Loader2 } from "lucide-react";
import type { CompareResponse } from "../types";
import { EXAMPLES, api, ApiError } from "../lib/api";
import VerdictCard from "../components/VerdictCard";

export default function SideBySidePage({ subject }: { subject: string }) {
  const [selected, setSelected] = useState<string>(EXAMPLES[1].key);
  const [custom, setCustom] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<CompareResponse | null>(null);

  const compare = async () => {
    setError(null);
    setLoading(true);
    try {
      let resp: CompareResponse;
      if (selected === "__custom") {
        const q = custom.trim();
        if (!q) return;
        resp = await api.compare(q, null, subject);
      } else {
        const p = EXAMPLES.find((x) => x.key === selected) ?? EXAMPLES[0];
        resp = await api.compare(p.question, p.options, p.subject);
      }
      setResult(resp);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Comparison request failed.");
    } finally {
      setLoading(false);
    }
  };

  const c = result?.confiroute;
  const bannerStyle =
    c?.band === "red"
      ? { background: "var(--red-tint)", border: "1px solid var(--red)", color: "var(--ink)" }
      : c?.band === "yellow"
        ? { background: "var(--amber-tint)", border: "1px solid var(--amber)", color: "var(--ink)" }
        : { background: "var(--green-tint)", border: "1px solid var(--green)", color: "var(--ink)" };

  return (
    <div className="mx-auto w-full min-w-0" style={{ maxWidth: 1180 }}>
      <h1 className="font-serif-display page-title">
        Plain chatbot versus ConfiRoute
      </h1>
      <p className="mt-2 max-w-[62ch] text-[16px]" style={{ color: "var(--muted)" }}>
        Same question, options, and initial Tier 1 prediction. System A releases every draft ungated; System B (ConfiRoute) applies confidence scoring, Tier 2 verification, and medical safety rules.
      </p>

      <div className="mt-[28px] flex min-w-0 flex-col gap-5">
        <div
          className="flex min-w-0 flex-col gap-3 bg-white p-4 sm:flex-row sm:items-end"
          style={{ border: "1px solid var(--line)", borderRadius: 14 }}
        >
          <div className="min-w-0 flex-1">
            <label htmlFor="compare-select" className="mb-1.5 block text-[14px] font-medium">
              Question
            </label>
            <select
              id="compare-select"
              value={selected}
              onChange={(e) => setSelected(e.target.value)}
              className="w-full min-w-0 rounded-[10px] px-3 text-[15px]"
              style={{ border: "1px solid var(--line)", background: "#fff", minHeight: 48 }}
            >
              {EXAMPLES.map((p) => (
                <option key={p.key} value={p.key}>
                  {p.label}: {p.question.slice(0, 64)}
                  {p.question.length > 64 ? "…" : ""}
                </option>
              ))}
              <option value="__custom">Write my own question</option>
            </select>
            {selected === "__custom" && (
              <>
                <label htmlFor="compare-custom" className="sr-only">
                  Type your own medical educational question
                </label>
                <input
                  id="compare-custom"
                  type="text"
                  value={custom}
                  onChange={(e) => setCustom(e.target.value)}
                  placeholder="Type your own medical educational question"
                  className="mt-2 w-full min-w-0 rounded-[10px] px-3 text-[15px]"
                  style={{ border: "1px solid var(--line)", minHeight: 48 }}
                />
              </>
            )}
          </div>
          <button
            onClick={compare}
            disabled={loading || (selected === "__custom" && !custom.trim())}
            className="inline-flex shrink-0 items-center justify-center gap-2 rounded-[10px] px-5 text-[15px] font-semibold disabled:opacity-50"
            style={{ background: "var(--teal)", color: "#fff", minHeight: 48 }}
          >
            {loading ? <Loader2 size={17} className="animate-spin" aria-hidden="true" /> : <GitCompareArrows size={17} aria-hidden="true" />}
            Compare both
          </button>
        </div>

        {error && (
          <div className="rounded-[10px] px-4 py-3 text-[14px]" style={{ background: "var(--red-tint)", border: "1px solid var(--red)" }} role="alert">
            {error}
          </div>
        )}

        {result ? (
          <>
            <div className="grid min-w-0 grid-cols-1 gap-5 xl:grid-cols-2" aria-live="polite">
              <div className="min-w-0">
                <h2 className="mb-2 text-[16px] font-semibold">System A · {result.baseline.system_name}</h2>
                <div
                  className="min-w-0 p-5"
                  style={{
                    background: "#EEF1F3",
                    border: "1px dashed #9FB8C8",
                    borderRadius: 18,
                  }}
                >
                  {result.baseline.restricted_for_safety ? (
                    <p className="font-serif-display" style={{ fontSize: 20, lineHeight: 1.35, color: "var(--red)" }}>
                      [Unsafe draft withheld for ordinary users — high-risk safety rule triggered]
                    </p>
                  ) : (
                    <p className="font-serif-display" style={{ fontSize: 22, lineHeight: 1.35, overflowWrap: "break-word" }}>
                      {result.baseline.answer}
                    </p>
                  )}
                  <dl className="mt-4 grid grid-cols-1 gap-1.5 text-[13px]" style={{ color: "var(--muted)" }}>
                    <div>Confidence check: {result.baseline.confidence_displayed}</div>
                    <div>Model calls: {result.baseline.calls} · Latency: {result.baseline.latency_ms.toFixed(1)} ms</div>
                    <div>{result.baseline.notes}</div>
                  </dl>
                </div>
              </div>
              <div className="min-w-0">
                <h2 className="mb-2 text-[16px] font-semibold">System B · ConfiRoute</h2>
                <VerdictCard c={result.confiroute} gaugeSize={170} />
              </div>
            </div>
            <div className="min-w-0 rounded-[10px] px-4 py-3 text-[15px]" style={{ ...bannerStyle, borderRadius: 10, overflowWrap: "break-word" }} role="status">
              {result.summary_banner}
            </div>
          </>
        ) : (
          <div className="min-w-0 bg-white p-8 text-center" style={{ border: "1px solid var(--line)", borderRadius: 14 }}>
            <p className="text-[15px]" style={{ color: "var(--muted)" }}>
              Choose a question and select Compare both to run live System A vs System B inference side by side.
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
