import { useState } from "react";
import { ArrowLeft, Loader2, ShieldCheck } from "lucide-react";
import type { AuthUser } from "../types";
import { api, API_BASE, ApiError, saveSession } from "../lib/api";

interface AuthPageProps {
  onAuthenticated: (user: AuthUser) => void;
  onBackToLanding?: () => void;
}

export default function AuthPage({ onAuthenticated, onBackToLanding }: AuthPageProps) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (loading) return;
    setError(null);
    setLoading(true);
    try {
      const res =
        mode === "login"
          ? await api.login(email.trim(), password)
          : await api.register(name.trim(), email.trim(), password);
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
      <div className="w-full max-w-[460px]">
        {onBackToLanding && (
          <div className="mb-4">
            <button
              type="button"
              onClick={onBackToLanding}
              className="inline-flex items-center gap-1.5 rounded-[8px] px-2.5 py-1.5 text-[14px] font-medium hover:underline"
              style={{ color: "var(--muted)", minHeight: 36 }}
            >
              <ArrowLeft size={15} aria-hidden="true" />
              Back to landing page
            </button>
          </div>
        )}
        <div className="mb-6 text-center">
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
          <div className="mb-5 grid grid-cols-2 gap-2 rounded-[10px] p-1" style={{ background: "var(--paper)", border: "1px solid var(--line)" }}>
            <button
              type="button"
              onClick={() => {
                setMode("login");
                setError(null);
              }}
              className="rounded-[8px] text-[14px] font-semibold"
              style={{
                background: mode === "login" ? "var(--ink)" : "transparent",
                color: mode === "login" ? "#fff" : "var(--ink)",
                minHeight: 44,
              }}
            >
              Sign in
            </button>
            <button
              type="button"
              onClick={() => {
                setMode("register");
                setError(null);
              }}
              className="rounded-[8px] text-[14px] font-semibold"
              style={{
                background: mode === "register" ? "var(--ink)" : "transparent",
                color: mode === "register" ? "#fff" : "var(--ink)",
                minHeight: 44,
              }}
            >
              Register
            </button>
          </div>

          <h1 className="font-serif-display text-[24px]" style={{ color: "var(--ink)" }}>
            {mode === "login" ? "Welcome back" : "Create a student account"}
          </h1>
          <p className="mt-1 text-[14px]" style={{ color: "var(--muted)" }}>
            {mode === "login"
              ? "Sign in with your ConfiRoute credentials to ask questions or review cases."
              : "Public registration creates a standard USER account. Reviewer and Admin roles are provisioned locally."}
          </p>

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
                placeholder="student@confiroute.org"
                className="w-full rounded-[10px] px-3 text-[15px]"
                style={{ border: "1px solid var(--line)", background: "var(--paper)" }}
              />
            </div>

            <div>
              <label htmlFor="auth-password" className="mb-1 block text-[14px] font-medium">
                Password
              </label>
              <input
                id="auth-password"
                type="password"
                required
                minLength={mode === "register" ? 8 : 1}
                autoComplete={mode === "login" ? "current-password" : "new-password"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder={mode === "register" ? "At least 8 characters" : "Enter password"}
                className="w-full rounded-[10px] px-3 text-[15px]"
                style={{ border: "1px solid var(--line)", background: "var(--paper)" }}
              />
            </div>

            <button
              type="submit"
              disabled={loading}
              className="mt-2 inline-flex items-center justify-center gap-2 rounded-[10px] px-5 text-[15px] font-semibold disabled:opacity-60"
              style={{ background: "var(--teal)", color: "#fff", minHeight: 48 }}
            >
              {loading && <Loader2 size={16} className="animate-spin" aria-hidden="true" />}
              {mode === "login" ? "Sign in" : "Create account"}
            </button>
          </form>

          <div
            className="mt-5 flex items-start gap-2.5 rounded-[10px] px-3.5 py-3 text-[13px]"
            style={{ background: "var(--paper)", border: "1px solid var(--line)", color: "var(--muted)" }}
          >
            <ShieldCheck size={18} className="mt-0.5 shrink-0" style={{ color: "var(--teal)" }} aria-hidden="true" />
            <span>
              ConfiRoute is an educational AI prototype. It does not provide professional medical diagnosis,
              treatment or emergency medical services.
            </span>
          </div>
        </div>
      </div>
    </div>
  );
}
