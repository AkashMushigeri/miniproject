import { useEffect, useRef } from "react";
import {
  MessageCircle,
  Inbox,
  Columns2,
  LayoutDashboard,
  RefreshCw,
  FlaskConical,
  Menu,
  X,
} from "lucide-react";
import { PRESETS } from "../lib/mockBackend";

export type PageKey = "chat" | "queue" | "compare" | "dashboard";

const SUBJECTS = ["General", "Pharmacology", "Medicine", "Surgery", "Pediatrics", "Anatomy", "Physiology"];

interface SidebarProps {
  page: PageKey;
  setPage: (p: PageKey) => void;
  waitingCount: number;
  subject: string;
  setSubject: (s: string) => void;
  onExample: (presetKey: string) => void;
  onRefresh: () => void;
  refreshing: boolean;
  reviewer: string;
  setReviewer: (r: string) => void;
  alertLimits: { escPct: number; backlog: number; repeatLow: number };
  setAlertLimits: (l: { escPct: number; backlog: number; repeatLow: number }) => void;
  onSeed: () => void;
  mobileOpen: boolean;
  setMobileOpen: (b: boolean) => void;
}

export default function Sidebar(props: SidebarProps) {
  const {
    page,
    setPage,
    waitingCount,
    subject,
    setSubject,
    onExample,
    onRefresh,
    refreshing,
    reviewer,
    setReviewer,
    alertLimits,
    setAlertLimits,
    onSeed,
    mobileOpen,
    setMobileOpen,
  } = props;

  const menuButtonRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);

  // Close mobile menu on Escape and return focus to menu button
  useEffect(() => {
    if (!mobileOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setMobileOpen(false);
        menuButtonRef.current?.focus();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [mobileOpen, setMobileOpen]);

  const nav = (
    <nav aria-label="Main navigation" className="mt-6 flex min-w-0 flex-col gap-1.5">
      <NavBtn
        active={page === "chat"}
        onClick={() => {
          setPage("chat");
          setMobileOpen(false);
        }}
        icon={<MessageCircle size={18} aria-hidden="true" focusable="false" />}
        label="Chat"
      />
      <NavBtn
        active={page === "queue"}
        onClick={() => {
          setPage("queue");
          setMobileOpen(false);
        }}
        icon={<Inbox size={18} aria-hidden="true" focusable="false" />}
        label="Review queue"
        badge={waitingCount}
      />
      <NavBtn
        active={page === "compare"}
        onClick={() => {
          setPage("compare");
          setMobileOpen(false);
        }}
        icon={<Columns2 size={18} aria-hidden="true" focusable="false" />}
        label="Side by side"
      />
      <NavBtn
        active={page === "dashboard"}
        onClick={() => {
          setPage("dashboard");
          setMobileOpen(false);
        }}
        icon={<LayoutDashboard size={18} aria-hidden="true" focusable="false" />}
        label="Dashboard"
      />
    </nav>
  );

  const context = (
    <div className="mt-6 flex min-w-0 flex-col gap-5">
      {/* mode chip */}
      <div>
        <span
          className="inline-flex min-h-[32px] items-center gap-2 rounded-full px-3 py-1.5 text-[13px] font-medium"
          style={{ background: "var(--amber-tint)", color: "#5C4600", border: "1px solid #E8D9A8" }}
        >
          <span className="inline-block h-2 w-2 shrink-0 rounded-full" style={{ background: "var(--amber)" }} aria-hidden="true" />
          Demo mode: simulated scores
        </span>
      </div>

      {page === "chat" && (
        <>
          <div className="min-w-0">
            <label htmlFor="subject" className="mb-1.5 block text-[14px] font-medium" style={{ color: "#EAF2F6" }}>
              Subject
            </label>
            <select
              id="subject"
              value={subject}
              onChange={(e) => setSubject(e.target.value)}
              className="w-full rounded-[10px] px-3 text-[14px]"
              style={{ background: "#16394F", color: "#EAF2F6", border: "1px solid #2A4E66", minHeight: 44 }}
            >
              {SUBJECTS.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
          </div>
          <div className="min-w-0">
            <p className="mb-2 text-[14px] font-medium" style={{ color: "#EAF2F6" }} id="example-heading">
              Try an example
            </p>
            <div className="flex min-w-0 flex-col gap-2" role="group" aria-labelledby="example-heading">
              {PRESETS.map((p) => (
                <button
                  key={p.key}
                  onClick={() => onExample(p.key)}
                  className="rounded-[10px] px-3 text-left text-[14px] transition-colors hover:underline"
                  style={{ background: "#16394F", color: "#EAF2F6", border: "1px solid #2A4E66", minHeight: 44 }}
                >
                  {p.label}
                </button>
              ))}
            </div>
          </div>
          <div className="min-w-0">
            <button
              onClick={onRefresh}
              disabled={refreshing}
              aria-live="polite"
              className="inline-flex w-full items-center justify-center gap-2 rounded-[10px] px-3 text-[14px] font-semibold disabled:opacity-60"
              style={{ background: "#EAF2F6", color: "var(--ink)", minHeight: 44 }}
            >
              <RefreshCw size={16} aria-hidden="true" focusable="false" className={refreshing ? "animate-spin" : ""} />
              {refreshing ? "Checking…" : "Refresh"}
            </button>
            <p className="mt-1.5 text-[13px] leading-snug" style={{ color: "#9FB8C8" }}>
              Re-checks pending answers for reviewer decisions.
            </p>
          </div>
        </>
      )}

      {page === "queue" && (
        <div className="min-w-0">
          <label htmlFor="reviewer" className="mb-1.5 block text-[14px] font-medium" style={{ color: "#EAF2F6" }}>
            Reviewer name
          </label>
          <input
            id="reviewer"
            type="text"
            autoComplete="username"
            value={reviewer}
            onChange={(e) => setReviewer(e.target.value)}
            className="w-full rounded-[10px] px-3 text-[14px]"
            style={{ background: "#16394F", color: "#EAF2F6", border: "1px solid #2A4E66", minHeight: 44 }}
            placeholder="reviewer1"
          />
          <p className="mt-1.5 text-[13px]" style={{ color: "#9FB8C8" }}>
            Your name is recorded with every decision.
          </p>
        </div>
      )}

      {page === "dashboard" && (
        <>
          <div className="min-w-0">
            <p className="mb-2 text-[14px] font-medium" style={{ color: "#EAF2F6" }} id="alert-limits-heading">
              Alert limits
            </p>
            <div className="flex min-w-0 flex-col gap-2.5" role="group" aria-labelledby="alert-limits-heading">
              <label className="min-w-0 text-[13px]" style={{ color: "#9FB8C8" }} htmlFor="limit-esc">
                Escalation rate over last 20 (%)
              </label>
              <input
                id="limit-esc"
                type="number"
                min={1}
                max={100}
                value={alertLimits.escPct}
                onChange={(e) =>
                  setAlertLimits({ ...alertLimits, escPct: Number(e.target.value) || 0 })
                }
                className="w-full rounded-[10px] px-3 text-[14px]"
                style={{ background: "#16394F", color: "#EAF2F6", border: "1px solid #2A4E66", minHeight: 44 }}
              />
              <label className="min-w-0 text-[13px]" style={{ color: "#9FB8C8" }} htmlFor="limit-backlog">
                Review backlog (waiting)
              </label>
              <input
                id="limit-backlog"
                type="number"
                min={1}
                max={100}
                value={alertLimits.backlog}
                onChange={(e) =>
                  setAlertLimits({ ...alertLimits, backlog: Number(e.target.value) || 0 })
                }
                className="w-full rounded-[10px] px-3 text-[14px]"
                style={{ background: "#16394F", color: "#EAF2F6", border: "1px solid #2A4E66", minHeight: 44 }}
              />
              <label className="min-w-0 text-[13px]" style={{ color: "#9FB8C8" }} htmlFor="limit-repeat">
                Repeated low-confidence in one subject
              </label>
              <input
                id="limit-repeat"
                type="number"
                min={1}
                max={20}
                value={alertLimits.repeatLow}
                onChange={(e) =>
                  setAlertLimits({ ...alertLimits, repeatLow: Number(e.target.value) || 0 })
                }
                className="w-full rounded-[10px] px-3 text-[14px]"
                style={{ background: "#16394F", color: "#EAF2F6", border: "1px solid #2A4E66", minHeight: 44 }}
              />
            </div>
          </div>
          <div className="min-w-0">
            <button
              onClick={onSeed}
              className="inline-flex w-full items-center justify-center gap-2 rounded-[10px] px-3 text-[14px] font-semibold"
              style={{ background: "#EAF2F6", color: "var(--ink)", minHeight: 44 }}
            >
              <FlaskConical size={16} aria-hidden="true" focusable="false" />
              Load simulated sample traffic
            </button>
            <p className="mt-1.5 text-[13px] leading-snug" style={{ color: "#9FB8C8" }}>
              These figures come from simulated demo traffic.
            </p>
          </div>
        </>
      )}
    </div>
  );

  return (
    <>
      {/* desktop sidebar */}
      <aside
        className="fixed inset-y-0 left-0 hidden w-[260px] min-w-0 flex-col overflow-y-auto overflow-x-hidden px-5 pb-6 pt-6 md:flex"
        style={{ background: "var(--ink)" }}
        aria-label="ConfiRoute sidebar"
      >
        <Brand />
        {nav}
        {context}
        <div className="mt-auto pt-8">
          <p className="text-[13px] leading-snug" style={{ color: "#9FB8C8" }}>
            Research prototype on exam-style questions. Not medical advice.
          </p>
        </div>
      </aside>
      {/* mobile top bar */}
      <div
        className="mobile-bar sticky top-0 z-30 flex min-w-0 items-center justify-between gap-2 px-4 py-3 md:hidden"
        style={{ background: "var(--ink)" }}
      >
        <button
          ref={menuButtonRef}
          onClick={() => setMobileOpen(!mobileOpen)}
          aria-expanded={mobileOpen}
          aria-controls="mobile-menu-panel"
          aria-label={mobileOpen ? "Close menu" : "Open menu"}
          className="inline-flex items-center gap-2 rounded-[10px] px-3 text-[14px] font-semibold"
          style={{ background: "#16394F", color: "#EAF2F6", border: "1px solid #2A4E66", minHeight: 44, minWidth: 44 }}
        >
          {mobileOpen ? <X size={18} aria-hidden="true" /> : <Menu size={18} aria-hidden="true" />}
          {mobileOpen ? "Close" : "Menu"}
        </button>
        <div className="min-w-0 flex-1 text-center">
          <div className="font-serif-display truncate" style={{ color: "#EAF2F6", fontSize: 20 }}>
            ConfiRoute
          </div>
        </div>
        <span
          className="inline-flex shrink-0 items-center rounded-full px-2 py-1 text-[12px] font-semibold"
          style={{ background: "var(--amber-tint)", color: "#5C4600" }}
        >
          Demo
        </span>
      </div>
      {mobileOpen && (
        <div
          ref={panelRef}
          id="mobile-menu-panel"
          className="mobile-panel z-30 max-h-[calc(100dvh-64px)] min-w-0 overflow-y-auto overflow-x-hidden px-5 pb-6 pt-2 md:hidden"
          style={{ background: "var(--ink)" }}
        >
          <div className="-mt-1 mb-2 text-[14px]" style={{ color: "#9FB8C8" }}>
            Knows when to ask a human
          </div>
          {nav}
          {context}
          <p className="mt-6 text-[13px]" style={{ color: "#9FB8C8" }}>
            Research prototype on exam-style questions. Not medical advice.
          </p>
        </div>
      )}
    </>
  );
}

function Brand() {
  return (
    <div className="min-w-0">
      <div className="font-serif-display" style={{ color: "#EAF2F6", fontSize: 26, fontWeight: 600 }}>
        ConfiRoute
      </div>
      <div className="mt-0.5 text-[14px]" style={{ color: "#9FB8C8" }}>
        Knows when to ask a human
      </div>
    </div>
  );
}

function NavBtn({
  active,
  onClick,
  icon,
  label,
  badge,
}: {
  active: boolean;
  onClick: () => void;
  icon: React.ReactNode;
  label: string;
  badge?: number;
}) {
  return (
    <button
      onClick={onClick}
      aria-current={active ? "page" : undefined}
      className="flex min-w-0 items-center justify-between gap-2 rounded-[10px] px-3 text-[15px] font-medium transition-colors"
      style={{
        background: active ? "#1D4763" : "transparent",
        color: "#EAF2F6",
        border: active ? "1px solid #2A4E66" : "1px solid transparent",
        minHeight: 48,
      }}
    >
      <span className="inline-flex min-w-0 items-center gap-2.5">
        <span style={{ color: active ? "#fff" : "#9FB8C8" }} aria-hidden="true">{icon}</span>
        <span className="truncate">{label}</span>
      </span>
      {typeof badge === "number" && badge > 0 && (
        <span
          className="inline-flex min-h-[24px] min-w-[28px] shrink-0 items-center justify-center rounded-full px-1.5 py-0.5 text-[12px] font-semibold"
          style={{ background: "var(--red)", color: "#fff" }}
          aria-label={`${badge} waiting`}
        >
          {badge}
        </span>
      )}
    </button>
  );
}
