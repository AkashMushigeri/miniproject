import { useState } from "react";
import { GitCompareArrows } from "lucide-react";
import type { Case } from "../types";
import { PRESETS, mockBackend } from "../lib/mockBackend";
import VerdictCard from "../components/VerdictCard";

function plainAnswerFor(c: Case): string {
  // plain chatbot always shows the draft with full confidence
  return c.tier1_answer;
}

export default function SideBySidePage({ subject }: { subject: string }) {
  const [selected, setSelected] = useState<string>(PRESETS[1].key);
  const [custom, setCustom] = useState("");
  const [result, setResult] = useState<Case | null>(null);

  const compare = () => {
    if (selected === "__custom") {
      const q = custom.trim();
      if (!q) return;
      const c = mockBackend.askSync(q, null, subject);
      setResult(c);
    } else {
      const p = PRESETS.find((x) => x.key === selected)!;
      const c = mockBackend.askSync(p.question, p.options, subject);
      setResult(c);
    }
  };

  const banner = result
    ? result.band === "red"
      ? "The plain chatbot would have shown this answer with full confidence. ConfiRoute held it for a human reviewer."
      : result.band === "yellow"
        ? "ConfiRoute asked the stronger model to double-check before answering."
        : "Both gave an answer. ConfiRoute confirmed high confidence, so it let the answer through."
    : null;

  const bannerStyle =
    result?.band === "red"
      ? { background: "var(--red-tint)", border: "1px solid var(--red)", color: "var(--ink)" }
      : result?.band === "yellow"
        ? { background: "var(--amber-tint)", border: "1px solid var(--amber)", color: "var(--ink)" }
        : { background: "var(--green-tint)", border: "1px solid var(--green)", color: "var(--ink)" };

  return (
    <div className="mx-auto w-full min-w-0" style={{ maxWidth: 1180 }}>
      <h1 className="font-serif-display page-title">
        Plain chatbot versus ConfiRoute
      </h1>
      <p className="mt-2 max-w-[62ch] text-[16px]" style={{ color: "var(--muted)" }}>
        Same question, two systems. One always sounds sure. One knows when it should not.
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
              {PRESETS.map((p) => (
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
                  Type your own exam-style question
                </label>
                <input
                  id="compare-custom"
                  type="text"
                  value={custom}
                  onChange={(e) => setCustom(e.target.value)}
                  placeholder="Type your own exam-style question"
                  className="mt-2 w-full min-w-0 rounded-[10px] px-3 text-[15px]"
                  style={{ border: "1px solid var(--line)", minHeight: 48 }}
                />
              </>
            )}
          </div>
          <button
            onClick={compare}
            disabled={selected === "__custom" && !custom.trim()}
            className="inline-flex shrink-0 items-center justify-center gap-2 rounded-[10px] px-5 text-[15px] font-semibold disabled:opacity-50"
            style={{ background: "var(--teal)", color: "#fff", minHeight: 48 }}
          >
            <GitCompareArrows size={17} aria-hidden="true" focusable="false" />
            Compare both
          </button>
        </div>

        {result ? (
          <>
            {/* Stack to one column on 375px + 768px, two columns on 1280px */}
            <div className="grid min-w-0 grid-cols-1 gap-5 xl:grid-cols-2" aria-live="polite">
              <div className="min-w-0">
                <h2 className="mb-2 text-[16px] font-semibold">Plain chatbot</h2>
                <div
                  className="min-w-0 p-5"
                  style={{
                    background: "#EEF1F3",
                    border: "1px dashed #9FB8C8",
                    borderRadius: 18,
                  }}
                >
                  <p className="font-serif-display" style={{ fontSize: 22, lineHeight: 1.35, overflowWrap: "break-word" }}>
                    {plainAnswerFor(result)}
                  </p>
                  <p className="mt-3 text-[14px]" style={{ color: "var(--muted)" }}>
                    Shows every answer the same way, with no checks.
                  </p>
                  <p className="mt-1 text-[14px]" style={{ color: "var(--muted)" }}>
                    No confidence score. No second opinion. No human.
                  </p>
                </div>
              </div>
              <div className="min-w-0">
                <h2 className="mb-2 text-[16px] font-semibold">ConfiRoute</h2>
                <VerdictCard c={result} gaugeSize={170} />
              </div>
            </div>
            {banner && (
              <div className="min-w-0 rounded-[10px] px-4 py-3 text-[15px]" style={{ ...bannerStyle, borderRadius: 10, overflowWrap: "break-word" }} role="status">
                {banner}
              </div>
            )}
          </>
        ) : (
          <div className="min-w-0 bg-white p-8 text-center" style={{ border: "1px solid var(--line)", borderRadius: 14 }}>
            <p className="text-[15px]" style={{ color: "var(--muted)" }}>
              Choose a question and select Compare both to see the two systems side by side.
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
