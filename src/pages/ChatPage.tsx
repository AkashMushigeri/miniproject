import { useEffect, useRef, useState } from "react";
import { Send, Loader2, History, MessageSquarePlus } from "lucide-react";
import type { Case, ConversationSummary } from "../types";
import VerdictCard from "../components/VerdictCard";

interface ChatPageProps {
  thread: Case[];
  history: Case[];
  conversations: ConversationSummary[];
  activeConversationId: number | null;
  pending: boolean;
  error: string | null;
  onAsk: (q: string, opts: Case["options"], context?: string | null) => void;
  onRetry: () => void;
  onNewConversation: () => void;
  onSelectConversation: (conversationId: number) => void;
  onRequestReview?: (caseId: number) => Promise<void>;
  lastQuestion: string;
}

export default function ChatPage({
  thread,
  history,
  conversations,
  activeConversationId,
  pending,
  error,
  onAsk,
  onRetry,
  onNewConversation,
  onSelectConversation,
  onRequestReview,
  lastQuestion,
}: ChatPageProps) {
  const [input, setInput] = useState("");
  const [showOpts, setShowOpts] = useState(false);
  const [showContext, setShowContext] = useState(false);
  const [showSavedHistory, setShowSavedHistory] = useState(false);
  const [opts, setOpts] = useState({ A: "", B: "", C: "", D: "" });
  const [context, setContext] = useState("");
  const [announcement, setAnnouncement] = useState("");
  const prevCount = useRef(thread.length);
  const bottomAnchorRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (pending) {
      setShowSavedHistory(false);
      bottomAnchorRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
    }
  }, [pending]);

  useEffect(() => {
    if (thread.length > prevCount.current) {
      const latest = thread[thread.length - 1];
      if (latest) {
        const bandText =
          latest.band === "green"
            ? "answered directly"
            : latest.band === "yellow"
              ? "verified by Tier 2"
              : "held for a human reviewer";
        setAnnouncement(
          `New answer added. Confidence ${latest.score.toFixed(2)}, ${bandText}. ${latest.reason}`
        );
      }
      bottomAnchorRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
    }
    prevCount.current = thread.length;
  }, [thread]);

  const submit = (e?: React.FormEvent) => {
    e?.preventDefault();
    const q = input.trim();
    if (!q || pending) return;
    const allOptsFilled = opts.A.trim() && opts.B.trim() && opts.C.trim() && opts.D.trim();
    const hasAnyOpt = opts.A.trim() || opts.B.trim() || opts.C.trim() || opts.D.trim();
    if (hasAnyOpt && !allOptsFilled) {
      return;
    }
    onAsk(
      q,
      allOptsFilled
        ? { A: opts.A.trim(), B: opts.B.trim(), C: opts.C.trim(), D: opts.D.trim() }
        : null,
      context.trim() || null
    );
    setInput("");
    setContext("");
  };

  const hasPartialOpts =
    Boolean(opts.A.trim() || opts.B.trim() || opts.C.trim() || opts.D.trim()) &&
    !(opts.A.trim() && opts.B.trim() && opts.C.trim() && opts.D.trim());

  const displayedCases = showSavedHistory ? [...history].reverse() : thread;

  return (
    <div className="mx-auto w-full min-w-0" style={{ maxWidth: 1180 }}>
      <p className="sr-only" role="status" aria-live="polite" aria-atomic="true">
        {announcement}
      </p>

      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="font-serif-display page-title">
            Ask a medical question
          </h1>
          <p className="mt-2 max-w-[62ch] text-[16px]" style={{ color: "var(--muted)" }}>
            ConfiRoute predicts evidence-supported answers, measures three confidence signals, and routes uncertain or high-risk queries to Tier 2 verification or human review.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {conversations.length > 0 && (
            <select
              aria-label="Previous conversations"
              value={activeConversationId ?? ""}
              onChange={(e) => {
                const v = e.target.value;
                if (v) {
                  setShowSavedHistory(false);
                  onSelectConversation(Number(v));
                }
              }}
              className="max-w-[230px] rounded-[10px] px-3 text-[13px] font-medium"
              style={{ background: "#fff", color: "var(--ink)", border: "1px solid var(--line)", minHeight: 44 }}
            >
              <option value="">Previous conversations ({conversations.length})</option>
              {conversations.map((conv) => (
                <option key={conv.id} value={conv.id}>
                  {conv.title.slice(0, 42)}{conv.title.length > 42 ? "…" : ""} ({conv.case_count})
                </option>
              ))}
            </select>
          )}
          {(thread.length > 0 || activeConversationId !== null) && (
            <button
              type="button"
              onClick={() => {
                setShowSavedHistory(false);
                onNewConversation();
              }}
              className="inline-flex items-center gap-1.5 rounded-[10px] px-3.5 text-[14px] font-semibold"
              style={{ background: "#fff", color: "var(--ink)", border: "1px solid var(--line)", minHeight: 44 }}
            >
              <MessageSquarePlus size={16} aria-hidden="true" />
              New chat
            </button>
          )}
          {history.length > 0 && (
            <button
              type="button"
              onClick={() => setShowSavedHistory((v) => !v)}
              className="inline-flex items-center gap-2 rounded-[10px] px-3.5 text-[14px] font-semibold"
              style={{
                background: showSavedHistory ? "var(--ink)" : "#fff",
                color: showSavedHistory ? "#fff" : "var(--ink)",
                border: "1px solid var(--line)",
                minHeight: 44,
              }}
            >
              <History size={16} aria-hidden="true" />
              {showSavedHistory ? "Current session" : `Saved history (${history.length})`}
            </button>
          )}
        </div>
      </div>

      <div className="mt-[28px] flex min-w-0 flex-col gap-5 pb-52">
        {displayedCases.length === 0 && !pending && (
          <div
            className="min-w-0 bg-white p-6"
            style={{ border: "1px solid var(--line)", borderRadius: 18 }}
          >
            <h2 className="font-serif-display section-title">
              How each answer is decided
            </h2>
            <ul className="mt-4 flex flex-col gap-3 text-[16px]">
              <li className="flex min-w-0 items-start gap-3">
                <span className="mt-1.5 inline-block h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: "var(--green)" }} aria-hidden="true" />
                <span>0.80 or higher (with evidence &amp; no risk flags): answered directly by Tier 1</span>
              </li>
              <li className="flex min-w-0 items-start gap-3">
                <span className="mt-1.5 inline-block h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: "var(--amber)" }} aria-hidden="true" />
                <span>0.50 to 0.79: independently re-checked by Tier 2 (BM25 + Gradient Boosting)</span>
              </li>
              <li className="flex min-w-0 items-start gap-3">
                <span className="mt-1.5 inline-block h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: "var(--red)" }} aria-hidden="true" />
                <span>Below 0.50, abstained, vague, or any high-risk topic: held for a human reviewer</span>
              </li>
            </ul>
            <p className="mt-4 text-[14px]" style={{ color: "var(--muted)" }}>
              Try an example from the sidebar (runs live backend inference), or type your own question below.
            </p>
          </div>
        )}

        <div className="flex min-w-0 flex-col gap-5">
          {displayedCases.map((c) => (
            <div key={c.id} className="flex min-w-0 flex-col gap-2">
              <div className="flex justify-end">
                <div
                  className="max-w-[88%] min-w-0 rounded-[14px] rounded-br-[6px] px-4 py-2.5 text-[16px] sm:max-w-[80%]"
                  style={{ background: "var(--teal-tint)", color: "var(--ink)", border: "1px solid var(--line)", overflowWrap: "break-word" }}
                >
                  {c.question}
                  {c.options && (
                    <span className="mt-1 block text-[14px]" style={{ color: "var(--muted)", overflowWrap: "break-word" }}>
                      A. {c.options.A} · B. {c.options.B} · C. {c.options.C} · D. {c.options.D}
                    </span>
                  )}
                </div>
              </div>
              <VerdictCard c={c} onRequestReview={onRequestReview} />
            </div>
          ))}
        </div>

        {pending && (
          <div
            className="min-w-0 bg-white p-5 sm:p-6"
            style={{ border: "1px solid var(--line)", borderRadius: 18 }}
            role="status"
            aria-live="polite"
            aria-busy="true"
            aria-label="Running ML inference and confidence checks"
          >
            <div className="flex min-w-0 flex-col gap-5 lg:flex-row lg:gap-8">
              <div className="flex min-w-0 justify-center lg:order-2 lg:w-[220px] lg:shrink-0">
                <div className="flex min-w-0 flex-col items-center" style={{ width: 190, maxWidth: "100%", opacity: 0.55 }}>
                  <svg width={190} height={118} viewBox="0 0 200 124" aria-hidden="true" focusable="false" style={{ maxWidth: "100%", height: "auto" }}>
                    <path d="M 20 100 A 80 80 0 0 1 180 100" fill="none" stroke="#D5E0E7" strokeWidth={15} strokeLinecap="butt" />
                    <circle cx={100} cy={100} r={7} fill="#D5E0E7" />
                  </svg>
                  <div className="font-serif-display" style={{ fontSize: 26, color: "var(--muted)" }} aria-hidden="true">
                    –.– –
                  </div>
                </div>
              </div>
              <div className="min-w-0 flex-1 lg:order-1">
                <div className="h-6 w-40 max-w-full rounded-full" style={{ background: "#E6EDF1" }} />
                <div className="mt-3 h-5 w-3/4 rounded-full" style={{ background: "#E6EDF1" }} />
                <div className="mt-2 h-5 w-1/2 rounded-full" style={{ background: "#E6EDF1" }} />
                <p className="mt-4 inline-flex min-h-[44px] items-center gap-2 text-[15px]" style={{ color: "var(--muted)" }}>
                  <Loader2 size={18} aria-hidden="true" focusable="false" className="animate-spin" />
                  Running retrieval, safety rules, and confidence scoring...
                </p>
              </div>
            </div>
          </div>
        )}

        {error && (
          <div
            className="flex min-w-0 flex-col gap-3 rounded-[10px] px-4 py-3 sm:flex-row sm:items-center sm:justify-between"
            style={{ background: "var(--red-tint)", border: "1px solid var(--red)" }}
            role="alert"
          >
            <p className="min-w-0 text-[15px]" style={{ color: "var(--ink)", overflowWrap: "break-word" }}>
              {error}
            </p>
            <button
              onClick={onRetry}
              className="inline-flex shrink-0 items-center justify-center rounded-[10px] px-4 text-[14px] font-semibold"
              style={{ background: "var(--ink)", color: "#fff", minHeight: 44 }}
            >
              Retry{lastQuestion ? `: ${lastQuestion.slice(0, 32)}…` : ""}
            </button>
          </div>
        )}
        <div ref={bottomAnchorRef} aria-hidden="true" />
      </div>

      <div
        className="fixed bottom-0 left-0 right-0 z-20 px-3 pb-3 pt-3 sm:px-4 md:left-[260px]"
        style={{ background: "var(--paper)", borderTop: "1px solid var(--line)" }}
      >
        <form
          onSubmit={submit}
          className="mx-auto w-full min-w-0"
          style={{ maxWidth: 1180 }}
        >
          <div
            className="min-w-0 bg-white p-3"
            style={{ border: "1px solid var(--line)", borderRadius: 14 }}
          >
            <div className="flex min-w-0 flex-col gap-2 sm:flex-row sm:items-end">
              <div className="min-w-0 flex-1">
                <label htmlFor="chat-input" className="sr-only">
                  Type a medical question
                </label>
                <input
                  id="chat-input"
                  type="text"
                  autoComplete="off"
                  value={input}
                  onChange={(e) => setInput(e.target.value)}
                  placeholder="Ask a healthcare question, e.g. What is diabetes and what are its symptoms?"
                  className="w-full min-w-0 rounded-[10px] px-3 text-[16px] outline-none"
                  style={{ background: "var(--paper)", border: "1px solid var(--line)", color: "var(--ink)", minHeight: 48 }}
                />
              </div>
              <button
                type="submit"
                disabled={!input.trim() || pending || hasPartialOpts}
                className="inline-flex shrink-0 items-center justify-center gap-2 rounded-[10px] px-5 text-[15px] font-semibold disabled:opacity-50"
                style={{ background: "var(--teal)", color: "#fff", minHeight: 48, minWidth: 96 }}
              >
                <Send size={16} aria-hidden="true" focusable="false" />
                Ask
              </button>
            </div>
            {hasPartialOpts && (
              <p className="mt-1 px-1 text-[13px]" style={{ color: "var(--red)" }}>
                Please fill all four options A, B, C, and D (or clear them for an open-ended question).
              </p>
            )}
            <div className="mt-1 flex flex-wrap gap-x-5">
              <details className="min-w-0 px-1" onToggle={(e) => setShowOpts((e.target as HTMLDetailsElement).open)}>
                <summary className="min-h-[44px] text-[14px] font-medium" style={{ color: "var(--teal)" }} aria-expanded={showOpts}>
                  Add 4 MCQ options {showOpts ? "" : "(optional)"}
                </summary>
                <div className="mt-2 grid min-w-0 grid-cols-1 gap-2 sm:grid-cols-2">
                  {(["A", "B", "C", "D"] as const).map((k) => (
                    <label key={k} className="flex min-w-0 items-center gap-2 text-[14px]" htmlFor={`opt-${k}`}>
                      <span
                        className="inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-[13px] font-semibold"
                        style={{ background: "var(--paper)", border: "1px solid var(--line)" }}
                        aria-hidden="true"
                      >
                        {k}
                      </span>
                      <span className="sr-only">Option {k}</span>
                      <input
                        id={`opt-${k}`}
                        type="text"
                        value={opts[k]}
                        onChange={(e) => setOpts({ ...opts, [k]: e.target.value })}
                        placeholder={`Option ${k}`}
                        className="w-full min-w-0 rounded-[10px] px-3 text-[14px]"
                        style={{ border: "1px solid var(--line)", background: "#fff", minHeight: 44 }}
                      />
                    </label>
                  ))}
                </div>
              </details>
              <details className="min-w-0 px-1" onToggle={(e) => setShowContext((e.target as HTMLDetailsElement).open)}>
                <summary className="min-h-[44px] text-[14px] font-medium" style={{ color: "var(--teal)" }} aria-expanded={showContext}>
                  Add PubMed abstract context {showContext ? "" : "(optional)"}
                </summary>
                <div className="mt-2 min-w-0">
                  <textarea
                    value={context}
                    onChange={(e) => setContext(e.target.value)}
                    rows={2}
                    placeholder="Paste a biomedical research abstract context for yes/no/maybe QA..."
                    className="w-full min-w-0 rounded-[10px] px-3 py-2 text-[14px]"
                    style={{ border: "1px solid var(--line)", background: "#fff" }}
                  />
                </div>
              </details>
            </div>
          </div>
        </form>
      </div>
    </div>
  );
}
