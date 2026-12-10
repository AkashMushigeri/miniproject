import { useEffect, useState } from "react";
import { ArrowLeft, KeyRound, Loader2, ShieldAlert, ShieldCheck, Stethoscope, User as UserIcon } from "lucide-react";
import type { AuthUser, LoginPortal } from "../types";
import { api, API_BASE, ApiError, saveSession } from "../lib/api";

interface AuthPageProps {
  initialPortal?: LoginPortal;
  initialMode?: "login" | "register" | "reset";
  lockedPortal?: boolean;
  onAuthenticated: (user: AuthUser) => void;
  onNavigate?: (path: string) => void;
  onBackToLanding?: () => void;
}

const PORTAL_META: Record<
  LoginPortal,
  {
    title: string;
    subtitle: string;
    badge: string;
    accent: string;
    placeholderEmail: string;
    icon: React.ReactNode;
  }
> = {
  USER: {
    title: "User Sign In",
    subtitle: "Sign in to ask medical questions, view chat history, and track review status.",
    badge: "USER PORTAL",
    accent: "var(--teal)",
    placeholderEmail: "you@example.com",
    icon: <UserIcon size={16} aria-hidden="true" />,
  },
  REVIEWER: {
    title: "Reviewer Sign In",
    subtitle: "Clinical & educational review portal. Requires an authorized REVIEWER or ADMIN account.",
    badge: "REVIEWER PORTAL",
    accent: "#1D4763",
    placeholderEmail: "reviewer@hospital.org",
    icon: <Stethoscope size={16} aria-hidden="true" />,
  },
  ADMIN: {
    title: "Admin Sign In",
    subtitle: "System administration, user provisioning, analytics, and threshold controls.",
    badge: "ADMIN PORTAL",
    accent: "var(--ink)",
    placeholderEmail: "admin@hospital.org",
    icon: <ShieldAlert size={16} aria-hidden="true" />,
  },
};

export default function AuthPage({
  initialPortal = "USER",
  initialMode = "login",
  lockedPortal = false,
  onAuthenticated,
  onNavigate,
  onBackToLanding,
}: AuthPageProps) {
  const [portal, setPortal] = useState<LoginPortal>(initialPortal);
  const [mode, setMode] = useState<"login" | "register" | "reset">(initialMode);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [resetToken, setResetToken] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  useEffect(() => {
    setPortal(initialPortal);
  }, [initialPortal]);

  useEffect(() => {
    setMode(initialMode);
  }, [initialMode]);

  const meta = PORTAL_META[portal];

  const selectPortal = (nextPortal: LoginPortal) => {
    setPortal(nextPortal);
    setMode("login");
    setError(null);
    setSuccessMsg(null);
    if (onNavigate) {
      if (nextPortal === "REVIEWER") onNavigate("/reviewer/login");
      else if (nextPortal === "ADMIN") onNavigate("/admin/login");
      else onNavigate("/login");
    }
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (loading) return;
    setError(null);
    setSuccessMsg(null);
    setLoading(true);
    try {
      if (mode === "reset") {
        const res = await api.confirmPasswordReset(resetToken.trim(), password);
        setSuccessMsg(res.message);
        setResetToken("");
        setPassword("");
        setMode("login");
        return;
      }

      if (mode === "register") {
        const pw = password;
        if (pw.length < 8 || !/[A-Z]/.test(pw) || !/[a-z]/.test(pw) || !/\d/.test(pw)) {
          setError("Password must be at least 8 characters and include uppercase, lowercase, and a number.");
          return;
        }
        const res = await api.register(name.trim(), email.trim(), password);
        saveSession(res.access_token, res.user);
        onAuthenticated(res.user);
        return;
      }

      const res = await api.login(email.trim(), password, portal);
      saveSession(res.access_token, res.user);
      onAuthenticated(res.user);
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError(
          `Unable to reach the ConfiRoute backend (${API_BASE || "VITE_API_BASE_URL not configured"}).`
        );
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div
      className="flex min-h-screen flex-col items-center justify-center px-4 py-10"
      style={{ background: "var(--paper)" }}
    >
      <div className="w-full max-w-[500px]">
        {onBackToLanding && (
          <div className="mb-4 flex items-center justify-between">
            <button
              type="button"
              onClick={onBackToLanding}
              className="inline-flex items-center gap-1.5 rounded-[8px] px-2.5 py-1.5 text-[14px] font-medium hover:underline"
              style={{ color: "var(--muted)", minHeight: 36 }}
            >
              <ArrowLeft size={15} aria-hidden="true" />
              Back to landing page
            </button>
            {lockedPortal && onNavigate && (
              <button
                type="button"
                onClick={() => onNavigate("/login")}
                className="text-[13px] font-medium underline"
                style={{ color: "var(--teal)", minHeight: 36 }}
              >
                All portals sign in
              </button>
            )}
          </div>
        )}

        <div className="mb-5 text-center">
          <div className="font-serif-display text-[34px] font-semibold" style={{ color: "var(--ink)" }}>
            ConfiRoute
          </div>
          <p className="mt-1 text-[15px]" style={{ color: "var(--muted)" }}>
            Confidence-aware medical QA routing &amp; human-in-the-loop verification
          </p>
        </div>

        <div
          className="bg-white p-6 sm:p-7"
          style={{ border: "1px solid var(--line)", borderRadius: 18 }}
        >
          {/* Portal selector */}
          {!lockedPortal && mode !== "reset" && (
            <div className="mb-5">
              <p className="mb-2 text-[12px] font-semibold uppercase tracking-wide" style={{ color: "var(--muted)" }}>
                Select Sign-In Portal
              </p>
              <div
                className="grid grid-cols-3 gap-1.5 rounded-[12px] p-1"
                style={{ background: "var(--paper)", border: "1px solid var(--line)" }}
                role="tablist"
                aria-label="Portal selection"
              >
                {(["USER", "REVIEWER", "ADMIN"] as const).map((pKey) => {
                  const active = portal === pKey;
                  return (
                    <button
                      key={pKey}
                      type="button"
                      role="tab"
                      aria-selected={active}
                      onClick={() => selectPortal(pKey)}
                      className="flex items-center justify-center gap-1.5 rounded-[9px] px-2 text-[13px] font-semibold transition-colors"
                      style={{
                        background: active ? PORTAL_META[pKey].accent : "transparent",
                        color: active ? "#fff" : "var(--ink)",
                        minHeight: 42,
                      }}
                    >
                      {PORTAL_META[pKey].icon}
                      <span>{pKey === "USER" ? "User" : pKey === "REVIEWER" ? "Reviewer" : "Admin"}</span>
                    </button>
                  );
                })}
              </div>
            </div>
          )}

          <div className="flex items-center justify-between gap-2">
            <span
              className="inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-bold tracking-wide"
              style={{ background: "var(--teal-tint)", color: "var(--ink)", border: "1px solid var(--line)" }}
            >
              {meta.icon}
              {mode === "register" ? "USER REGISTRATION" : mode === "reset" ? "PASSWORD RESET" : meta.badge}
            </span>
            {portal === "USER" && mode !== "reset" && (
              <button
                type="button"
                onClick={() => {
                  const next = mode === "login" ? "register" : "login";
                  setMode(next);
                  setError(null);
                  setSuccessMsg(null);
                  if (onNavigate) onNavigate(next === "register" ? "/register" : "/login");
                }}
                className="text-[13px] font-semibold underline"
                style={{ color: "var(--teal)", minHeight: 32 }}
              >
                {mode === "login" ? "Create user account" : "Back to sign in"}
              </button>
            )}
          </div>

          <h1 className="font-serif-display mt-3 text-[24px]" style={{ color: "var(--ink)" }}>
            {mode === "register"
              ? "Create a user account"
              : mode === "reset"
                ? "Set password with reset token"
                : meta.title}
          </h1>
          <p className="mt-1 text-[14px]" style={{ color: "var(--muted)" }}>
            {mode === "register"
              ? "Public registration creates a standard USER account. Reviewer and Admin accounts are provisioned securely by an administrator."
              : mode === "reset"
                ? "Enter the single-use reset token provided by your administrator and choose a strong new password."
                : meta.subtitle}
          </p>

          {successMsg && (
            <div
              className="mt-4 rounded-[10px] px-3.5 py-2.5 text-[14px]"
              style={{ background: "var(--green-tint)", border: "1px solid var(--green)", color: "var(--ink)" }}
              role="status"
            >
              {successMsg}
            </div>
          )}

          {error && (
            <div
              className="mt-4 rounded-[10px] px-3.5 py-2.5 text-[14px]"
              style={{ background: "var(--red-tint)", border: "1px solid var(--red)", color: "var(--ink)" }}
              role="alert"
            >
              {error}
            </div>
          )}

          <form onSubmit={submit} className="mt-5 flex flex-col gap-3.5">
            {mode === "register" && (
              <div>
                <label htmlFor="auth-name" className="mb-1 block text-[14px] font-medium">
                  Full name
                </label>
                <input
                  id="auth-name"
                  type="text"
                  required
                  minLength={2}
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Aarav Sharma"
                  className="w-full rounded-[10px] px-3 text-[15px]"
                  style={{ border: "1px solid var(--line)", background: "var(--paper)" }}
                />
              </div>
            )}

            {mode === "reset" ? (
              <div>
                <label htmlFor="auth-reset-token" className="mb-1 block text-[14px] font-medium">
                  One-time reset token
                </label>
                <input
                  id="auth-reset-token"
                  type="text"
                  required
                  minLength={16}
                  value={resetToken}
                  onChange={(e) => setResetToken(e.target.value)}
                  placeholder="Paste the reset token from your administrator"
                  className="w-full rounded-[10px] px-3 text-[15px]"
                  style={{ border: "1px solid var(--line)", background: "var(--paper)" }}
                />
              </div>
            ) : (
              <div>
                <label htmlFor="auth-email" className="mb-1 block text-[14px] font-medium">
                  Email address
                </label>
                <input
                  id="auth-email"
                  type="email"
                  required
                  autoComplete="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder={meta.placeholderEmail}
                  className="w-full rounded-[10px] px-3 text-[15px]"
                  style={{ border: "1px solid var(--line)", background: "var(--paper)" }}
                />
              </div>
            )}

            <div>
              <label htmlFor="auth-password" className="mb-1 block text-[14px] font-medium">
                {mode === "reset" ? "New password" : "Password"}
              </label>
              <input
                id="auth-password"
                type="password"
                required
                minLength={mode === "login" ? 1 : 8}
                autoComplete={mode === "login" ? "current-password" : "new-password"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder={mode === "login" ? "Enter password" : "At least 8 chars (upper, lower, number)"}
                className="w-full rounded-[10px] px-3 text-[15px]"
                style={{ border: "1px solid var(--line)", background: "var(--paper)" }}
              />
            </div>

            <button
              type="submit"
              disabled={loading}
              className="mt-2 inline-flex items-center justify-center gap-2 rounded-[10px] px-5 text-[15px] font-semibold disabled:opacity-60"
              style={{ background: meta.accent, color: "#fff", minHeight: 48 }}
            >
              {loading && <Loader2 size={16} className="animate-spin" aria-hidden="true" />}
              {mode === "register"
                ? "Create account"
                : mode === "reset"
                  ? "Reset password"
                  : meta.title}
            </button>
          </form>

          <div className="mt-4 flex flex-wrap items-center justify-between gap-2 text-[13px]">
            <button
              type="button"
              onClick={() => {
                setMode(mode === "reset" ? "login" : "reset");
                setError(null);
                setSuccessMsg(null);
              }}
              className="inline-flex items-center gap-1.5 font-medium underline"
              style={{ color: "var(--muted)", minHeight: 32 }}
            >
              <KeyRound size={14} aria-hidden="true" />
              {mode === "reset" ? "Back to sign in" : "Use a password reset token"}
            </button>
            {lockedPortal && onNavigate && (
              <div className="flex gap-3">
                {portal !== "USER" && (
                  <button type="button" onClick={() => selectPortal("USER")} className="underline" style={{ color: "var(--teal)", minHeight: 32 }}>
                    User login
                  </button>
                )}
                {portal !== "REVIEWER" && (
                  <button type="button" onClick={() => selectPortal("REVIEWER")} className="underline" style={{ color: "var(--teal)", minHeight: 32 }}>
                    Reviewer login
                  </button>
                )}
                {portal !== "ADMIN" && (
                  <button type="button" onClick={() => selectPortal("ADMIN")} className="underline" style={{ color: "var(--teal)", minHeight: 32 }}>
                    Admin login
                  </button>
                )}
              </div>
            )}
          </div>

          <div
            className="mt-5 flex items-start gap-2.5 rounded-[10px] px-3.5 py-3 text-[13px]"
            style={{ background: "var(--paper)", border: "1px solid var(--line)", color: "var(--muted)" }}
          >
            <ShieldCheck size={18} className="mt-0.5 shrink-0" style={{ color: "var(--teal)" }} aria-hidden="true" />
            <span>
              Portal access is verified server-side against your database role. Selecting a portal does not grant elevated privileges.
            </span>
          </div>
        </div>
      </div>
    </div>
  );
}
