import { useState } from "react";
import { KeyRound, Loader2, X } from "lucide-react";
import { api, ApiError } from "../lib/api";

interface ChangePasswordModalProps {
  open: boolean;
  forced?: boolean;
  onClose: () => void;
  onSuccess: () => void;
}

export default function ChangePasswordModal({
  open,
  forced = false,
  onClose,
  onSuccess,
}: ChangePasswordModalProps) {
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!open) return null;

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (newPassword !== confirmPassword) {
      setError("New passwords do not match.");
      return;
    }
    setLoading(true);
    try {
      await api.changePassword(currentPassword, newPassword);
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      onSuccess();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update password.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4"
      style={{ background: "rgba(15, 42, 61, 0.55)" }}
      role="dialog"
      aria-modal="true"
      aria-labelledby="cp-title"
    >
      <div
        className="w-full max-w-[460px] bg-white p-6"
        style={{ borderRadius: 16, border: "1px solid var(--line)" }}
      >
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-2">
            <KeyRound size={20} style={{ color: "var(--teal)" }} aria-hidden="true" />
            <h2 id="cp-title" className="font-serif-display text-[22px]" style={{ color: "var(--ink)" }}>
              {forced ? "Password update required" : "Change password"}
            </h2>
          </div>
          {!forced && (
            <button
              type="button"
              onClick={onClose}
              aria-label="Close"
              className="inline-flex items-center justify-center rounded-[8px] p-1"
              style={{ color: "var(--muted)", minHeight: 36, minWidth: 36 }}
            >
              <X size={18} />
            </button>
          )}
        </div>

        <p className="mt-1 text-[14px]" style={{ color: "var(--muted)" }}>
          {forced
            ? "Your administrator requires you to set a new personal password before continuing."
            : "Use at least 8 characters with uppercase, lowercase, and a number."}
        </p>

        {error && (
          <div
            className="mt-3 rounded-[10px] px-3 py-2 text-[14px]"
            style={{ background: "var(--red-tint)", border: "1px solid var(--red)", color: "var(--ink)" }}
            role="alert"
          >
            {error}
          </div>
        )}

        <form onSubmit={submit} className="mt-4 flex flex-col gap-3">
          <div>
            <label htmlFor="cp-current" className="mb-1 block text-[14px] font-medium">
              Current password
            </label>
            <input
              id="cp-current"
              type="password"
              required
              autoComplete="current-password"
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              className="w-full rounded-[10px] px-3 text-[15px]"
              style={{ border: "1px solid var(--line)", background: "var(--paper)" }}
            />
          </div>
          <div>
            <label htmlFor="cp-new" className="mb-1 block text-[14px] font-medium">
              New password
            </label>
            <input
              id="cp-new"
              type="password"
              required
              minLength={8}
              autoComplete="new-password"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              className="w-full rounded-[10px] px-3 text-[15px]"
              style={{ border: "1px solid var(--line)", background: "var(--paper)" }}
            />
          </div>
          <div>
            <label htmlFor="cp-confirm" className="mb-1 block text-[14px] font-medium">
              Confirm new password
            </label>
            <input
              id="cp-confirm"
              type="password"
              required
              minLength={8}
              autoComplete="new-password"
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              className="w-full rounded-[10px] px-3 text-[15px]"
              style={{ border: "1px solid var(--line)", background: "var(--paper)" }}
            />
          </div>
          <div className="mt-2 flex items-center justify-end gap-2">
            {!forced && (
              <button
                type="button"
                onClick={onClose}
                className="rounded-[10px] px-4 text-[14px] font-semibold"
                style={{ border: "1px solid var(--line)", color: "var(--ink)", minHeight: 44 }}
              >
                Cancel
              </button>
            )}
            <button
              type="submit"
              disabled={loading}
              className="inline-flex items-center gap-2 rounded-[10px] px-5 text-[14px] font-semibold disabled:opacity-60"
              style={{ background: "var(--teal)", color: "#fff", minHeight: 44 }}
            >
              {loading && <Loader2 size={15} className="animate-spin" />}
              Update password
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
