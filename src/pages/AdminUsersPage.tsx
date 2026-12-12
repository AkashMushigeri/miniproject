import { useCallback, useEffect, useState } from "react";
import {
  ChevronLeft,
  ChevronRight,
  Copy,
  Eye,
  KeyRound,
  Loader2,
  Search,
  UserPlus,
  X,
} from "lucide-react";
import type { AdminUserDetail, AuthUser } from "../types";
import { api, ApiError } from "../lib/api";

const FIXED_USER_EMAIL = "student@confiroute.org";
const FIXED_PRIVILEGED_EMAILS = new Set(["reviewer@confiroute.org", "admin@confiroute.org"]);

export default function AdminUsersPage({ currentUser }: { currentUser: AuthUser }) {
  const [users, setUsers] = useState<AdminUserDetail[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [search, setSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState("all");
  const [statusFilter, setStatusFilter] = useState("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);

  // Create account modal (USER accounts only; fixed single Reviewer & Admin enforced)
  const [createOpen, setCreateOpen] = useState(false);
  const [newName, setNewName] = useState("");
  const [newEmail, setNewEmail] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [creating, setCreating] = useState(false);

  // User detail & reset token modal
  const [detailUser, setDetailUser] = useState<AdminUserDetail | null>(null);
  const [resetTokenResult, setResetTokenResult] = useState<{ email: string; token: string; expiresAt: string } | null>(null);

  const load = useCallback(async () => {
    setError(null);
    setLoading(true);
    try {
      const res = await api.listUsersDirectory({
        search: search.trim() || undefined,
        role: roleFilter,
        status: statusFilter,
        page,
        page_size: 12,
      });
      setUsers(res.items);
      setTotal(res.total);
      setTotalPages(res.total_pages);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load users.");
    } finally {
      setLoading(false);
    }
  }, [search, roleFilter, statusFilter, page]);

  useEffect(() => {
    load();
  }, [load]);

  const handleToggleActive = async (u: AdminUserDetail) => {
    setError(null);
    setToast(null);
    try {
      await api.updateUserStatus(u.id, !u.is_active);
      setToast(`${u.email} ${!u.is_active ? "activated" : "deactivated"}.`);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Status update failed.");
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setToast(null);
    setCreating(true);
    try {
      const res = await api.createAdminUser({
        name: newName.trim(),
        email: newEmail.trim(),
        role: "USER",
        password: newPassword.trim() || null,
      });
      setCreateOpen(false);
      setNewName("");
      setNewEmail("");
      setNewPassword("");
      setToast(res.message);
      if (res.reset_token && res.reset_expires_at) {
        setResetTokenResult({
          email: res.user.email,
          token: res.reset_token,
          expiresAt: res.reset_expires_at,
        });
      }
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to create account.");
    } finally {
      setCreating(false);
    }
  };

  const handleIssueResetToken = async (u: AdminUserDetail) => {
    setError(null);
    setToast(null);
    try {
      const res = await api.resetUserPassword(u.id);
      setToast(res.message);
      if (res.reset_token && res.expires_at) {
        setResetTokenResult({
          email: u.email,
          token: res.reset_token,
          expiresAt: res.expires_at,
        });
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to reset account password.");
    }
  };

  return (
    <div className="mx-auto w-full min-w-0" style={{ maxWidth: 1180 }}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="font-serif-display page-title">Admin · User Management</h1>
          <p className="mt-2 max-w-[66ch] text-[16px]" style={{ color: "var(--muted)" }}>
            Search registered accounts, activate or deactivate user accounts, create standard USER accounts, and issue password reset tokens. Only the single configured Reviewer and Admin accounts are permitted.
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            setError(null);
            setCreateOpen(true);
          }}
          className="inline-flex items-center gap-2 rounded-[10px] px-4 text-[14px] font-semibold"
          style={{ background: "var(--teal)", color: "#fff", minHeight: 44 }}
        >
          <UserPlus size={16} aria-hidden="true" />
          Create User Account
        </button>
      </div>

      <div className="mt-[26px] flex flex-col gap-4">
        {toast && (
          <div
            className="rounded-[10px] px-4 py-3 text-[14px] font-medium"
            style={{ background: "var(--green-tint)", border: "1px solid var(--green)", color: "var(--ink)" }}
            role="status"
          >
            {toast}
          </div>
        )}
        {error && (
          <div
            className="rounded-[10px] px-4 py-3 text-[14px]"
            style={{ background: "var(--red-tint)", border: "1px solid var(--red)", color: "var(--ink)" }}
            role="alert"
          >
            {error}
          </div>
        )}

        {/* Filters */}
        <div
          className="flex flex-col gap-3 bg-white p-4 sm:flex-row sm:items-center sm:justify-between"
          style={{ border: "1px solid var(--line)", borderRadius: 14 }}
        >
          <div className="relative min-w-[240px] flex-1">
            <Search
              size={15}
              className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2"
              style={{ color: "var(--muted)" }}
              aria-hidden="true"
            />
            <input
              type="text"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              placeholder="Search users by name or email..."
              aria-label="Search users"
              className="w-full rounded-[10px] pl-9 pr-3 text-[14px]"
              style={{ border: "1px solid var(--line)", background: "var(--paper)", minHeight: 42 }}
            />
          </div>
          <div className="flex flex-wrap gap-2">
            <select
              aria-label="Filter by role"
              value={roleFilter}
              onChange={(e) => {
                setRoleFilter(e.target.value);
                setPage(1);
              }}
              className="rounded-[10px] px-3 text-[14px]"
              style={{ border: "1px solid var(--line)", background: "var(--paper)", minHeight: 42 }}
            >
              <option value="all">All roles</option>
              <option value="USER">USER</option>
              <option value="REVIEWER">REVIEWER</option>
              <option value="ADMIN">ADMIN</option>
            </select>
            <select
              aria-label="Filter by status"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setPage(1);
              }}
              className="rounded-[10px] px-3 text-[14px]"
              style={{ border: "1px solid var(--line)", background: "var(--paper)", minHeight: 42 }}
            >
              <option value="all">All statuses</option>
              <option value="active">Active</option>
              <option value="inactive">Deactivated</option>
            </select>
          </div>
        </div>

        {/* Users Table */}
        <div className="table-scroll bg-white" style={{ border: "1px solid var(--line)", borderRadius: 14 }}>
          {loading && users.length === 0 ? (
            <p className="p-6 text-[15px]" style={{ color: "var(--muted)" }}>
              Loading user directory…
            </p>
          ) : users.length === 0 ? (
            <p className="p-6 text-[15px]" style={{ color: "var(--muted)" }}>
              No users matched your search criteria.
            </p>
          ) : (
            <table className="w-full min-w-[940px] text-left text-[14px]">
              <thead>
                <tr style={{ borderBottom: "1px solid var(--line)", color: "var(--muted)" }}>
                  <th className="px-4 py-3 font-medium">User</th>
                  <th className="px-4 py-3 font-medium">Role</th>
                  <th className="px-4 py-3 font-medium">Status</th>
                  <th className="px-4 py-3 font-medium">Cases / Reviews</th>
                  <th className="px-4 py-3 font-medium">Last Login</th>
                  <th className="px-4 py-3 font-medium">Actions</th>
                </tr>
              </thead>
              <tbody>
                {users.map((u) => {
                  const emailLower = u.email.trim().toLowerCase();
                  const isFixedPrivileged =
                    FIXED_PRIVILEGED_EMAILS.has(emailLower) || u.role.toUpperCase() !== "USER";
                  const isFixedAccount = isFixedPrivileged || emailLower === FIXED_USER_EMAIL;
                  return (
                  <tr key={u.id} style={{ borderBottom: "1px solid #EAF0F4" }}>
                    <td className="px-4 py-3">
                      <div className="font-semibold" style={{ color: "var(--ink)" }}>
                        {u.name} {u.id === currentUser.id && <span className="text-[12px]" style={{ color: "var(--teal)" }}>(You)</span>}
                      </div>
                      <div className="text-[13px]" style={{ color: "var(--muted)" }}>
                        {u.email}
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className="inline-flex rounded-full px-2.5 py-0.5 text-[12px] font-semibold"
                        style={{
                          background: u.role === "ADMIN" ? "var(--ink)" : u.role === "REVIEWER" ? "var(--teal-tint)" : "var(--paper)",
                          color: u.role === "ADMIN" ? "#fff" : "var(--ink)",
                          border: "1px solid var(--line)",
                        }}
                      >
                        {u.role}
                      </span>
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className="inline-flex rounded-full px-2.5 py-0.5 text-[12px] font-semibold"
                        style={{
                          background: u.is_active ? "var(--green-tint)" : "var(--red-tint)",
                          color: u.is_active ? "#145339" : "#8D251F",
                        }}
                      >
                        {u.is_active ? "Active" : "Deactivated"}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-[13px]" style={{ color: "var(--muted)" }}>
                      {u.total_cases} cases · {u.total_reviews} reviews
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-[13px]" style={{ color: "var(--muted)" }}>
                      {u.last_login_at ? new Date(u.last_login_at).toLocaleString() : "Never"}
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex flex-wrap gap-1.5">
                        <button
                          type="button"
                          onClick={() => setDetailUser(u)}
                          className="inline-flex items-center gap-1 rounded-[8px] px-2.5 text-[12px] font-semibold"
                          style={{ border: "1px solid var(--line)", minHeight: 34 }}
                        >
                          <Eye size={13} /> Details
                        </button>
                        <button
                          type="button"
                          onClick={() => handleToggleActive(u)}
                          disabled={u.id === currentUser.id || isFixedAccount}
                          title={isFixedAccount ? "Fixed system accounts cannot be deactivated" : undefined}
                          className="rounded-[8px] px-2.5 text-[12px] font-semibold disabled:opacity-40"
                          style={{
                            border: "1px solid var(--line)",
                            color: u.is_active ? "var(--red)" : "var(--green)",
                            minHeight: 34,
                          }}
                        >
                          {u.is_active ? "Deactivate" : "Activate"}
                        </button>
                        {!isFixedPrivileged && (
                          <button
                            type="button"
                            onClick={() => handleIssueResetToken(u)}
                            className="inline-flex items-center gap-1 rounded-[8px] px-2.5 text-[12px] font-semibold"
                            style={{ border: "1px solid var(--line)", color: "var(--ink)", minHeight: 34 }}
                          >
                            <KeyRound size={13} /> Reset Password
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </div>

        {totalPages > 1 && (
          <div className="flex items-center justify-between bg-white px-4 py-3" style={{ border: "1px solid var(--line)", borderRadius: 12 }}>
            <span className="text-[13px]" style={{ color: "var(--muted)" }}>
              Page {page} of {totalPages} ({total} accounts)
            </span>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="inline-flex items-center gap-1 rounded-[8px] px-3 text-[13px] font-semibold disabled:opacity-40"
                style={{ border: "1px solid var(--line)", minHeight: 36 }}
              >
                <ChevronLeft size={15} /> Prev
              </button>
              <button
                type="button"
                disabled={page >= totalPages}
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                className="inline-flex items-center gap-1 rounded-[8px] px-3 text-[13px] font-semibold disabled:opacity-40"
                style={{ border: "1px solid var(--line)", minHeight: 36 }}
              >
                Next <ChevronRight size={15} />
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Create User / Reviewer Modal */}
      {createOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center p-4"
          style={{ background: "rgba(15, 42, 61, 0.55)" }}
          role="dialog"
          aria-modal="true"
          aria-labelledby="create-user-title"
        >
          <div className="w-full max-w-[480px] bg-white p-6" style={{ borderRadius: 16, border: "1px solid var(--line)" }}>
            <div className="flex items-start justify-between gap-2">
              <h2 id="create-user-title" className="font-serif-display text-[22px]" style={{ color: "var(--ink)" }}>
                Create Standard User Account
              </h2>
              <button
                type="button"
                onClick={() => setCreateOpen(false)}
                aria-label="Close"
                className="rounded-[8px] p-1"
                style={{ minHeight: 36, minWidth: 36 }}
              >
                <X size={18} />
              </button>
            </div>
            <p className="mt-1 text-[13px]" style={{ color: "var(--muted)" }}>
              Creates a standard USER account. Additional REVIEWER or ADMIN accounts are disabled. Leave initial password blank to generate a one-time onboarding reset token.
            </p>
            <form onSubmit={handleCreate} className="mt-4 flex flex-col gap-3">
              <div>
                <label htmlFor="cu-name" className="mb-1 block text-[14px] font-medium">
                  Full name
                </label>
                <input
                  id="cu-name"
                  type="text"
                  required
                  minLength={2}
                  value={newName}
                  onChange={(e) => setNewName(e.target.value)}
                  placeholder="Aarav Sharma"
                  className="w-full rounded-[10px] px-3 text-[14px]"
                  style={{ border: "1px solid var(--line)", background: "var(--paper)" }}
                />
              </div>
              <div>
                <label htmlFor="cu-email" className="mb-1 block text-[14px] font-medium">
                  Email address
                </label>
                <input
                  id="cu-email"
                  type="email"
                  required
                  value={newEmail}
                  onChange={(e) => setNewEmail(e.target.value)}
                  placeholder="user@hospital.org"
                  className="w-full rounded-[10px] px-3 text-[14px]"
                  style={{ border: "1px solid var(--line)", background: "var(--paper)" }}
                />
              </div>
              <div>
                <label className="mb-1 block text-[14px] font-medium">Role</label>
                <div
                  className="rounded-[10px] px-3 py-2.5 text-[14px] font-semibold"
                  style={{ border: "1px solid var(--line)", background: "var(--paper)", color: "var(--ink)" }}
                >
                  USER (Fixed policy: single Reviewer &amp; single Admin)
                </div>
              </div>
              <div>
                <label htmlFor="cu-pw" className="mb-1 block text-[14px] font-medium">
                  Initial password (optional, min 10 chars)
                </label>
                <input
                  id="cu-pw"
                  type="password"
                  minLength={10}
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  placeholder="Leave blank to issue one-time reset token"
                  className="w-full rounded-[10px] px-3 text-[14px]"
                  style={{ border: "1px solid var(--line)", background: "var(--paper)" }}
                />
              </div>
              <div className="mt-2 flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setCreateOpen(false)}
                  className="rounded-[10px] px-4 text-[14px] font-semibold"
                  style={{ border: "1px solid var(--line)", minHeight: 44 }}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={creating}
                  className="inline-flex items-center gap-2 rounded-[10px] px-5 text-[14px] font-semibold disabled:opacity-60"
                  style={{ background: "var(--teal)", color: "#fff", minHeight: 44 }}
                >
                  {creating && <Loader2 size={15} className="animate-spin" />}
                  Create Account
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* User Detail Modal */}
      {detailUser && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center p-4"
          style={{ background: "rgba(15, 42, 61, 0.55)" }}
          role="dialog"
          aria-modal="true"
        >
          <div className="w-full max-w-[460px] bg-white p-6" style={{ borderRadius: 16, border: "1px solid var(--line)" }}>
            <div className="flex items-start justify-between">
              <h2 className="font-serif-display text-[22px]" style={{ color: "var(--ink)" }}>
                Account Details (#{detailUser.id})
              </h2>
              <button type="button" onClick={() => setDetailUser(null)} aria-label="Close" style={{ minHeight: 36, minWidth: 36 }}>
                <X size={18} />
              </button>
            </div>
            <dl className="mt-4 space-y-2 text-[14px]">
              <div><strong>Name:</strong> {detailUser.name}</div>
              <div><strong>Email:</strong> {detailUser.email}</div>
              <div><strong>Role:</strong> {detailUser.role}</div>
              <div><strong>Status:</strong> {detailUser.is_active ? "Active" : "Deactivated"}</div>
              <div><strong>Must change password:</strong> {detailUser.must_change_password ? "Yes" : "No"}</div>
              <div><strong>Created:</strong> {new Date(detailUser.created_at).toLocaleString()}</div>
              <div><strong>Last login:</strong> {detailUser.last_login_at ? new Date(detailUser.last_login_at).toLocaleString() : "Never"}</div>
              <div><strong>Questions submitted:</strong> {detailUser.total_cases} ({detailUser.pending_cases} pending)</div>
              <div><strong>Reviews completed:</strong> {detailUser.total_reviews}</div>
            </dl>
          </div>
        </div>
      )}

      {/* One-time Reset Token Display Modal */}
      {resetTokenResult && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center p-4"
          style={{ background: "rgba(15, 42, 61, 0.55)" }}
          role="dialog"
          aria-modal="true"
        >
          <div className="w-full max-w-[520px] bg-white p-6" style={{ borderRadius: 16, border: "1px solid var(--line)" }}>
            <div className="flex items-start justify-between">
              <h2 className="font-serif-display text-[22px]" style={{ color: "var(--ink)" }}>
                One-Time Password Setup Token
              </h2>
              <button type="button" onClick={() => setResetTokenResult(null)} aria-label="Close" style={{ minHeight: 36, minWidth: 36 }}>
                <X size={18} />
              </button>
            </div>
            <p className="mt-2 text-[14px]" style={{ color: "var(--muted)" }}>
              Share this single-use token securely with <strong>{resetTokenResult.email}</strong>. They can enter it under{" "}
              <em>Use a password reset token</em> on the sign-in page. Expires {new Date(resetTokenResult.expiresAt).toLocaleString()}.
            </p>
            <div className="mt-3 flex items-center gap-2 rounded-[10px] p-3" style={{ background: "var(--paper)", border: "1px solid var(--line)" }}>
              <code className="flex-1 break-all text-[13px]">{resetTokenResult.token}</code>
              <button
                type="button"
                onClick={() => navigator.clipboard?.writeText(resetTokenResult.token)}
                className="inline-flex shrink-0 items-center gap-1 rounded-[8px] px-3 text-[12px] font-semibold"
                style={{ background: "var(--ink)", color: "#fff", minHeight: 36 }}
              >
                <Copy size={13} /> Copy
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
