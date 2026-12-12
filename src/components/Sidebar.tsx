import { useEffect, useRef } from "react";
import {
  ClipboardCheck,
  Columns2,
  Cpu,
  FileSearch,
  Inbox,
  KeyRound,
  LayoutDashboard,
  Loader2,
  LogOut,
  Menu,
  MessageCircle,
  RefreshCw,
  ShieldCheck,
  User as UserIcon,
  Users,
  X,
} from "lucide-react";
import type { AppSettings, AuthUser } from "../types";
import { EXAMPLES, SUBJECTS } from "../lib/api";

export type PageKey =
  | "chat"
  | "my-reviews"
  | "compare"
  | "dashboard"
  | "profile"
  | "reviewer-dashboard"
  | "queue"
  | "admin-dashboard"
  | "admin-users"
  | "admin-reviewers"
  | "admin-queries"
  | "admin-settings"
  | "admin-audit-logs";

interface SidebarProps {
  user: AuthUser;
  onLogout: () => void;
  onOpenChangePassword: () => void;
  onGoHome?: () => void;
  page: PageKey;
  setPage: (p: PageKey) => void;
  waitingCount: number;
  myReviewPendingCount: number;
  subject: string;
  setSubject: (s: string) => void;
  onExample: (presetKey: string) => void;
  pending?: boolean;
  activeExampleKey?: string | null;
  onRefresh: () => void;
  refreshing: boolean;
  refreshStatus?: string | null;
  alertLimits: { escPct: number; backlog: number; repeatLow: number };
  setAlertLimits: (l: { escPct: number; backlog: number; repeatLow: number }) => void;
  appSettings: AppSettings | null;
  onSaveThresholdSettings?: (updates: Partial<AppSettings>) => void;
  mobileOpen: boolean;
  setMobileOpen: (b: boolean) => void;
}

export default function Sidebar(props: SidebarProps) {
  const {
    user,
    onLogout,
    onOpenChangePassword,
    onGoHome,
    page,
    setPage,
    waitingCount,
    myReviewPendingCount,
    subject,
    setSubject,
    onExample,
    pending = false,
    activeExampleKey = null,
    onRefresh,
    refreshing,
    refreshStatus = null,
    alertLimits,
    setAlertLimits,
    mobileOpen,
    setMobileOpen,
  } = props;

  const menuButtonRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const role = user.role.toUpperCase();
  const isAdmin = role === "ADMIN";
  const canReview = role === "REVIEWER" || role === "ADMIN";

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

  const selectPage = (next: PageKey) => {
    setPage(next);
    setMobileOpen(false);
  };

  const nav = (
    <nav aria-label="Main navigation" className="mt-6 flex min-w-0 flex-col gap-1">
      {isAdmin && (
        <>
          <p className="px-3 pb-1 text-[11px] font-bold uppercase tracking-wider" style={{ color: "#9FB8C8" }}>
            Admin Portal
          </p>
          <NavBtn
            active={page === "admin-dashboard"}
            onClick={() => selectPage("admin-dashboard")}
            icon={<LayoutDashboard size={17} aria-hidden="true" />}
            label="System Analytics"
          />
          <NavBtn
            active={page === "admin-users"}
            onClick={() => selectPage("admin-users")}
            icon={<Users size={17} aria-hidden="true" />}
            label="User Management"
          />
          <NavBtn
            active={page === "admin-reviewers"}
            onClick={() => selectPage("admin-reviewers")}
            icon={<ClipboardCheck size={17} aria-hidden="true" />}
            label="Reviewer Management"
          />
          <NavBtn
            active={page === "admin-queries"}
            onClick={() => selectPage("admin-queries")}
            icon={<Inbox size={17} aria-hidden="true" />}
            label="Query Management"
          />
          <NavBtn
            active={page === "admin-settings"}
            onClick={() => selectPage("admin-settings")}
            icon={<Cpu size={17} aria-hidden="true" />}
            label="System Settings"
          />
          <NavBtn
            active={page === "admin-audit-logs"}
            onClick={() => selectPage("admin-audit-logs")}
            icon={<FileSearch size={17} aria-hidden="true" />}
            label="Audit Logs"
          />
        </>
      )}

      {canReview && (
        <>
          <p className="mt-3 px-3 pb-1 text-[11px] font-bold uppercase tracking-wider" style={{ color: "#9FB8C8" }}>
            Reviewer Portal
          </p>
          <NavBtn
            active={page === "reviewer-dashboard"}
            onClick={() => selectPage("reviewer-dashboard")}
            icon={<ShieldCheck size={17} aria-hidden="true" />}
            label="Reviewer Dashboard"
          />
          <NavBtn
            active={page === "queue"}
            onClick={() => selectPage("queue")}
            icon={<Inbox size={17} aria-hidden="true" />}
            label="Review Queue"
            badge={waitingCount}
          />
        </>
      )}

      <p className={`${canReview ? "mt-3" : ""} px-3 pb-1 text-[11px] font-bold uppercase tracking-wider`} style={{ color: "#9FB8C8" }}>
        {role === "USER" ? "User Portal" : "Medical QA Workspace"}
      </p>
      <NavBtn
        active={page === "chat"}
        onClick={() => selectPage("chat")}
        icon={<MessageCircle size={17} aria-hidden="true" />}
        label="Ask Question"
      />
      <NavBtn
        active={page === "my-reviews"}
        onClick={() => selectPage("my-reviews")}
        icon={<ClipboardCheck size={17} aria-hidden="true" />}
        label="My Review Status"
        badge={myReviewPendingCount}
      />
      <NavBtn
        active={page === "compare"}
        onClick={() => selectPage("compare")}
        icon={<Columns2 size={17} aria-hidden="true" />}
        label="Side by Side"
      />
      <NavBtn
        active={page === "dashboard"}
        onClick={() => selectPage("dashboard")}
        icon={<LayoutDashboard size={17} aria-hidden="true" />}
        label={role === "USER" ? "User Dashboard" : "Live Activity"}
      />
      <NavBtn
        active={page === "profile"}
        onClick={() => selectPage("profile")}
        icon={<UserIcon size={17} aria-hidden="true" />}
        label="My Profile"
      />
    </nav>
  );

  const context = (
    <div className="mt-5 flex min-w-0 flex-col gap-4">
      <div>
        <span
          className="inline-flex min-h-[30px] items-center gap-2 rounded-full px-3 py-1 text-[12px] font-medium"
          style={{ background: "var(--green-tint)", color: "#145339", border: "1px solid #BCE2CE" }}
        >
          <span className="inline-block h-2 w-2 shrink-0 rounded-full" style={{ background: "var(--green)" }} aria-hidden="true" />
          Live ML routing active
        </span>
      </div>

      {page === "chat" && (
        <>
          <div className="min-w-0">
            <label htmlFor="subject" className="mb-1.5 block text-[13px] font-medium" style={{ color: "#EAF2F6" }}>
              Subject
            </label>
            <select
              id="subject"
              value={subject}
              onChange={(e) => setSubject(e.target.value)}
              className="w-full rounded-[10px] px-3 text-[14px]"
              style={{ background: "#16394F", color: "#EAF2F6", border: "1px solid #2A4E66", minHeight: 42 }}
            >
              {SUBJECTS.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
          </div>
          <div className="min-w-0">
            <p className="mb-2 text-[13px] font-medium" style={{ color: "#EAF2F6" }} id="example-heading">
              Try an example
            </p>
            <div className="flex min-w-0 flex-col gap-1.5" role="group" aria-labelledby="example-heading">
              {EXAMPLES.map((p) => {
                const isRunning = Boolean(pending && activeExampleKey === p.key);
                return (
                  <button
                    key={p.key}
                    type="button"
                    disabled={pending}
                    onClick={() => onExample(p.key)}
                    aria-busy={isRunning}
                    className="flex items-center justify-between gap-2 rounded-[9px] px-3 py-2 text-left text-[13px] transition-colors hover:bg-[#1D4661] disabled:cursor-not-allowed disabled:opacity-60"
                    style={{
                      background: isRunning ? "#1D4661" : "#16394F",
                      color: "#EAF2F6",
                      border: isRunning ? "1px solid var(--teal)" : "1px solid #2A4E66",
                      minHeight: 40,
                    }}
                  >
                    <span className="min-w-0 leading-snug">{p.label}</span>
                    {isRunning && <Loader2 size={14} className="shrink-0 animate-spin" aria-hidden="true" />}
                  </button>
                );
              })}
            </div>
          </div>
          <div className="min-w-0">
            <button
              type="button"
              onClick={onRefresh}
              disabled={refreshing}
              aria-live="polite"
              className="inline-flex w-full items-center justify-center gap-2 rounded-[10px] px-3 text-[13px] font-semibold transition-opacity hover:opacity-95 disabled:opacity-60"
              style={{ background: "#EAF2F6", color: "var(--ink)", minHeight: 42 }}
            >
              <RefreshCw size={15} aria-hidden="true" focusable="false" className={refreshing ? "animate-spin" : ""} />
              {refreshing ? "Syncing…" : "Refresh status"}
            </button>
            {refreshStatus && (
              <p
                className="mt-1.5 text-center text-[11px]"
                style={{ color: refreshStatus.toLowerCase().includes("failed") ? "#FCA5A5" : "#9FB8C8" }}
                aria-live="polite"
              >
                {refreshStatus}
              </p>
            )}
          </div>
        </>
      )}

      {page === "dashboard" && (
        <div className="min-w-0">
          <p className="mb-2 text-[13px] font-medium" style={{ color: "#EAF2F6" }} id="alert-limits-heading">
            Alert limits
          </p>
          <div className="flex min-w-0 flex-col gap-2" role="group" aria-labelledby="alert-limits-heading">
            <label className="min-w-0 text-[12px]" style={{ color: "#9FB8C8" }} htmlFor="limit-esc">
              Escalation rate (%)
            </label>
            <input
              id="limit-esc"
              type="number"
              min={1}
              max={100}
              value={alertLimits.escPct}
              onChange={(e) => setAlertLimits({ ...alertLimits, escPct: Number(e.target.value) || 0 })}
              className="w-full rounded-[9px] px-3 text-[13px]"
              style={{ background: "#16394F", color: "#EAF2F6", border: "1px solid #2A4E66", minHeight: 38 }}
            />
            <label className="min-w-0 text-[12px]" style={{ color: "#9FB8C8" }} htmlFor="limit-backlog">
              Review backlog (waiting)
            </label>
            <input
              id="limit-backlog"
              type="number"
              min={1}
              max={100}
              value={alertLimits.backlog}
              onChange={(e) => setAlertLimits({ ...alertLimits, backlog: Number(e.target.value) || 0 })}
              className="w-full rounded-[9px] px-3 text-[13px]"
              style={{ background: "#16394F", color: "#EAF2F6", border: "1px solid #2A4E66", minHeight: 38 }}
            />
            <label className="min-w-0 text-[12px]" style={{ color: "#9FB8C8" }} htmlFor="limit-repeat">
              Repeated low-confidence
            </label>
            <input
              id="limit-repeat"
              type="number"
              min={1}
              max={20}
              value={alertLimits.repeatLow}
              onChange={(e) => setAlertLimits({ ...alertLimits, repeatLow: Number(e.target.value) || 0 })}
              className="w-full rounded-[9px] px-3 text-[13px]"
              style={{ background: "#16394F", color: "#EAF2F6", border: "1px solid #2A4E66", minHeight: 38 }}
            />
          </div>
        </div>
      )}
    </div>
  );

  const accountFooter = (
    <div className="mt-auto pt-6">
      <div className="mb-3 rounded-[10px] p-3" style={{ background: "#16394F", border: "1px solid #2A4E66" }}>
        <div className="flex items-center justify-between gap-2">
          <span className="truncate text-[14px] font-semibold" style={{ color: "#fff" }}>
            {user.name}
          </span>
          <span
            className="shrink-0 rounded-full px-2 py-0.5 text-[11px] font-semibold"
            style={{ background: "var(--teal)", color: "#fff" }}
          >
            {user.role}
          </span>
        </div>
        <div className="truncate text-[12px]" style={{ color: "#9FB8C8" }}>
          {user.email}
        </div>
        <div className="mt-2.5 flex flex-col gap-1.5">
          {role === "USER" && (
            <button
              type="button"
              onClick={() => {
                setMobileOpen(false);
                onOpenChangePassword();
              }}
              className="inline-flex w-full items-center justify-center gap-2 rounded-[8px] px-3 text-[12px] font-semibold"
              style={{ background: "#123247", color: "#EAF2F6", border: "1px solid #2A4E66", minHeight: 36 }}
            >
              <KeyRound size={13} aria-hidden="true" />
              Change password
            </button>
          )}
          <button
            type="button"
            onClick={onLogout}
            className="inline-flex w-full items-center justify-center gap-2 rounded-[8px] px-3 text-[13px] font-semibold"
            style={{ background: "#0F2A3D", color: "#EAF2F6", border: "1px solid #2A4E66", minHeight: 38 }}
          >
            <LogOut size={14} aria-hidden="true" />
            Sign out
          </button>
        </div>
      </div>
      <p className="text-[12px] leading-snug" style={{ color: "#9FB8C8" }}>
        Educational AI prototype. Not professional medical advice.
      </p>
    </div>
  );

  return (
    <>
      <aside
        className="fixed inset-y-0 left-0 hidden w-[260px] min-w-0 flex-col overflow-y-auto overflow-x-hidden px-5 pb-6 pt-6 md:flex"
        style={{ background: "var(--ink)" }}
        aria-label="ConfiRoute sidebar"
      >
        <Brand onGoHome={onGoHome} />
        {nav}
        {context}
        {accountFooter}
      </aside>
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
          {onGoHome ? (
            <button
              type="button"
              onClick={() => {
                setMobileOpen(false);
                onGoHome();
              }}
              className="font-serif-display truncate hover:underline"
              style={{ color: "#EAF2F6", fontSize: 20, minHeight: "unset" }}
              title="Back to ConfiRoute landing page"
            >
              ConfiRoute
            </button>
          ) : (
            <div className="font-serif-display truncate" style={{ color: "#EAF2F6", fontSize: 20 }}>
              ConfiRoute
            </div>
          )}
        </div>
        <span
          className="inline-flex shrink-0 items-center rounded-full px-2 py-1 text-[12px] font-semibold"
          style={{ background: "var(--teal)", color: "#fff" }}
        >
          {user.role}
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
          {accountFooter}
        </div>
      )}
    </>
  );
}

function Brand({ onGoHome }: { onGoHome?: () => void }) {
  return (
    <div className="min-w-0">
      {onGoHome ? (
        <button
          type="button"
          onClick={onGoHome}
          className="font-serif-display block text-left hover:underline"
          style={{ color: "#EAF2F6", fontSize: 26, fontWeight: 600, minHeight: "unset" }}
          title="Back to ConfiRoute landing page"
        >
          ConfiRoute
        </button>
      ) : (
        <div className="font-serif-display" style={{ color: "#EAF2F6", fontSize: 26, fontWeight: 600 }}>
          ConfiRoute
        </div>
      )}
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
      className="flex min-w-0 items-center justify-between gap-2 rounded-[10px] px-3 text-[14px] font-medium transition-colors"
      style={{
        background: active ? "#1D4763" : "transparent",
        color: "#EAF2F6",
        border: active ? "1px solid #2A4E66" : "1px solid transparent",
        minHeight: 42,
      }}
    >
      <span className="inline-flex min-w-0 items-center gap-2.5">
        <span style={{ color: active ? "#fff" : "#9FB8C8" }} aria-hidden="true">
          {icon}
        </span>
        <span className="truncate">{label}</span>
      </span>
      {typeof badge === "number" && badge > 0 && (
        <span
          className="inline-flex min-h-[22px] min-w-[26px] shrink-0 items-center justify-center rounded-full px-1.5 py-0.5 text-[11px] font-semibold"
          style={{ background: "var(--red)", color: "#fff" }}
          aria-label={`${badge} pending`}
        >
          {badge}
        </span>
      )}
    </button>
  );
}
