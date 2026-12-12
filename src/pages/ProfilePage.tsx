import { KeyRound, Mail, ShieldCheck, User as UserIcon } from "lucide-react";
import type { AuthUser, Case } from "../types";
import MetricCard from "../components/MetricCard";

export default function ProfilePage({
  user,
  cases,
  onOpenChangePassword,
  onOpenChat,
  onOpenMyReviews,
}: {
  user: AuthUser;
  cases: Case[];
  onOpenChangePassword: () => void;
  onOpenChat?: () => void;
  onOpenMyReviews?: () => void;
}) {
  const myCases = cases.filter((c) => c.user_id === user.id || user.role === "USER");
  const totalAsked = myCases.length;
  const escalated = myCases.filter((c) => c.route === "human").length;
  const pending = myCases.filter((c) => c.status === "pending" || c.status === "under_review").length;
  const resolved = myCases.filter((c) => c.status === "resolved").length;

  return (
    <div className="mx-auto w-full min-w-0" style={{ maxWidth: 960 }}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="font-serif-display page-title">My Profile</h1>
          <p className="mt-2 max-w-[62ch] text-[16px]" style={{ color: "var(--muted)" }}>
            View your account details, portal role permissions, and personal medical QA activity.
          </p>
        </div>
        {user.role.toUpperCase() === "USER" && (
          <button
            type="button"
            onClick={onOpenChangePassword}
            className="inline-flex items-center gap-2 rounded-[10px] px-4 text-[14px] font-semibold"
            style={{ background: "var(--teal)", color: "#fff", minHeight: 44 }}
          >
            <KeyRound size={15} aria-hidden="true" />
            Change password
          </button>
        )}
      </div>

      <div className="mt-[26px] flex flex-col gap-6">
        <section
          className="bg-white p-6"
          style={{ border: "1px solid var(--line)", borderRadius: 16 }}
        >
          <div className="flex flex-wrap items-center gap-4">
            <div
              className="flex h-14 w-14 shrink-0 items-center justify-center rounded-full"
              style={{ background: "var(--teal-tint)", color: "var(--teal)" }}
            >
              <UserIcon size={26} aria-hidden="true" />
            </div>
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="font-serif-display text-[24px]" style={{ color: "var(--ink)" }}>
                  {user.name}
                </h2>
                <span
                  className="rounded-full px-3 py-0.5 text-[12px] font-bold"
                  style={{ background: "var(--ink)", color: "#fff" }}
                >
                  {user.role}
                </span>
                <span
                  className="rounded-full px-2.5 py-0.5 text-[12px] font-semibold"
                  style={{
                    background: user.is_active ? "var(--green-tint)" : "var(--red-tint)",
                    color: user.is_active ? "#145339" : "#8D251F",
                  }}
                >
                  {user.is_active ? "Active" : "Inactive"}
                </span>
              </div>
              <p className="mt-1 inline-flex items-center gap-1.5 text-[14px]" style={{ color: "var(--muted)" }}>
                <Mail size={14} aria-hidden="true" />
                {user.email}
              </p>
            </div>
          </div>

          <dl className="mt-6 grid grid-cols-1 gap-4 border-t pt-5 text-[14px] sm:grid-cols-3" style={{ borderColor: "#EAF0F4" }}>
            <div>
              <dt style={{ color: "var(--muted)" }}>Account ID</dt>
              <dd className="mt-0.5 font-semibold" style={{ color: "var(--ink)" }}>#{user.id}</dd>
            </div>
            <div>
              <dt style={{ color: "var(--muted)" }}>Member since</dt>
              <dd className="mt-0.5 font-semibold" style={{ color: "var(--ink)" }}>
                {new Date(user.created_at).toLocaleDateString()}
              </dd>
            </div>
            <div>
              <dt style={{ color: "var(--muted)" }}>Last sign-in</dt>
              <dd className="mt-0.5 font-semibold" style={{ color: "var(--ink)" }}>
                {user.last_login_at ? new Date(user.last_login_at).toLocaleString() : "Current session"}
              </dd>
            </div>
          </dl>
        </section>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <MetricCard value={String(totalAsked)} label="Your submitted queries" />
          <MetricCard value={String(escalated)} label="Sent for human review" />
          <MetricCard value={String(pending)} label="Pending / under review" />
          <MetricCard value={String(resolved)} label="Completed reviews" />
        </div>

        <section
          className="flex flex-wrap items-center justify-between gap-3 bg-white p-5"
          style={{ border: "1px solid var(--line)", borderRadius: 14 }}
        >
          <div className="flex items-start gap-3">
            <ShieldCheck size={20} className="mt-0.5 shrink-0" style={{ color: "var(--teal)" }} aria-hidden="true" />
            <div className="text-[14px]" style={{ color: "var(--muted)" }}>
              Your chat history, conversations, and submitted review requests are isolated to your account and verified on every request.
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            {onOpenChat && (
              <button
                type="button"
                onClick={onOpenChat}
                className="rounded-[10px] px-4 text-[14px] font-semibold"
                style={{ background: "var(--teal)", color: "#fff", minHeight: 42 }}
              >
                Open Chatbot
              </button>
            )}
            {onOpenMyReviews && (
              <button
                type="button"
                onClick={onOpenMyReviews}
                className="rounded-[10px] px-4 text-[14px] font-semibold"
                style={{ border: "1px solid var(--line)", color: "var(--ink)", minHeight: 42 }}
              >
                Track My Reviews
              </button>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
