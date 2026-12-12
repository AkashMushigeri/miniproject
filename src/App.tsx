import { useCallback, useEffect, useState } from "react";
import { ShieldAlert } from "lucide-react";
import type { AppSettings, AuthUser, Case, ConversationSummary, LoginPortal } from "./types";
import {
  API_BASE,
  EXAMPLES,
  api,
  ApiError,
  clearSession,
  getStoredToken,
  getStoredUser,
} from "./lib/api";
import Sidebar, { type PageKey } from "./components/Sidebar";
import ChangePasswordModal from "./components/ChangePasswordModal";
import LandingPage from "./pages/LandingPage";
import AuthPage from "./pages/AuthPage";
import ChatPage from "./pages/ChatPage";
import MyReviewsPage from "./pages/MyReviewsPage";
import ProfilePage from "./pages/ProfilePage";
import ReviewerDashboardPage from "./pages/ReviewerDashboardPage";
import ReviewQueuePage from "./pages/ReviewQueuePage";
import SideBySidePage from "./pages/SideBySidePage";
import DashboardPage from "./pages/DashboardPage";
import AdminDashboardPage from "./pages/AdminDashboardPage";
import AdminUsersPage from "./pages/AdminUsersPage";
import AdminReviewersPage from "./pages/AdminReviewersPage";
import AdminQueriesPage from "./pages/AdminQueriesPage";
import AdminSettingsPage from "./pages/AdminSettingsPage";
import AdminAuditLogsPage from "./pages/AdminAuditLogsPage";

type RouteView = "landing" | "login" | "app";

interface ParsedRoute {
  view: RouteView;
  page: PageKey;
  portal: LoginPortal;
  authMode: "login" | "register" | "reset";
  lockedPortal: boolean;
  requiredRole?: "USER" | "REVIEWER" | "ADMIN";
}

function normalizePathname(raw: string): string {
  const cleaned = raw.replace(/\/+$/, "");
  return cleaned || "/";
}

function parseRoute(pathname: string): ParsedRoute {
  const p = normalizePathname(pathname);
  if (p === "/") {
    return { view: "landing", page: "chat", portal: "USER", authMode: "login", lockedPortal: false };
  }
  if (p === "/login") {
    return { view: "login", page: "chat", portal: "USER", authMode: "login", lockedPortal: false };
  }
  if (p === "/register") {
    return { view: "login", page: "chat", portal: "USER", authMode: "register", lockedPortal: false };
  }
  if (p === "/reset-password") {
    return { view: "login", page: "chat", portal: "USER", authMode: "reset", lockedPortal: false };
  }
  if (p === "/reviewer/login") {
    return { view: "login", page: "reviewer-dashboard", portal: "REVIEWER", authMode: "login", lockedPortal: true };
  }
  if (p === "/admin/login") {
    return { view: "login", page: "admin-dashboard", portal: "ADMIN", authMode: "login", lockedPortal: true };
  }
  if (p === "/app" || p === "/chat") {
    return { view: "app", page: "chat", portal: "USER", authMode: "login", lockedPortal: false };
  }
  if (p === "/my-reviews") {
    return { view: "app", page: "my-reviews", portal: "USER", authMode: "login", lockedPortal: false };
  }
  if (p === "/compare") {
    return { view: "app", page: "compare", portal: "USER", authMode: "login", lockedPortal: false };
  }
  if (p === "/dashboard") {
    return { view: "app", page: "dashboard", portal: "USER", authMode: "login", lockedPortal: false };
  }
  if (p === "/profile") {
    return { view: "app", page: "profile", portal: "USER", authMode: "login", lockedPortal: false };
  }
  if (p === "/reviewer" || p === "/reviewer/dashboard") {
    return { view: "app", page: "reviewer-dashboard", portal: "REVIEWER", authMode: "login", lockedPortal: true, requiredRole: "REVIEWER" };
  }
  if (p === "/reviewer/queue" || p === "/queue" || p === "/review") {
    return { view: "app", page: "queue", portal: "REVIEWER", authMode: "login", lockedPortal: true, requiredRole: "REVIEWER" };
  }
  if (p === "/admin" || p === "/admin/dashboard") {
    return { view: "app", page: "admin-dashboard", portal: "ADMIN", authMode: "login", lockedPortal: true, requiredRole: "ADMIN" };
  }
  if (p === "/admin/users") {
    return { view: "app", page: "admin-users", portal: "ADMIN", authMode: "login", lockedPortal: true, requiredRole: "ADMIN" };
  }
  if (p === "/admin/reviewers") {
    return { view: "app", page: "admin-reviewers", portal: "ADMIN", authMode: "login", lockedPortal: true, requiredRole: "ADMIN" };
  }
  if (p === "/admin/queries") {
    return { view: "app", page: "admin-queries", portal: "ADMIN", authMode: "login", lockedPortal: true, requiredRole: "ADMIN" };
  }
  if (p === "/admin/settings") {
    return { view: "app", page: "admin-settings", portal: "ADMIN", authMode: "login", lockedPortal: true, requiredRole: "ADMIN" };
  }
  if (p === "/admin/audit-logs") {
    return { view: "app", page: "admin-audit-logs", portal: "ADMIN", authMode: "login", lockedPortal: true, requiredRole: "ADMIN" };
  }
  return { view: "landing", page: "chat", portal: "USER", authMode: "login", lockedPortal: false };
}

function pageToPath(page: PageKey): string {
  switch (page) {
    case "chat":
      return "/app";
    case "my-reviews":
      return "/my-reviews";
    case "compare":
      return "/compare";
    case "dashboard":
      return "/dashboard";
    case "profile":
      return "/profile";
    case "reviewer-dashboard":
      return "/reviewer/dashboard";
    case "queue":
      return "/reviewer/queue";
    case "admin-dashboard":
      return "/admin/dashboard";
    case "admin-users":
      return "/admin/users";
    case "admin-reviewers":
      return "/admin/reviewers";
    case "admin-queries":
      return "/admin/queries";
    case "admin-settings":
      return "/admin/settings";
    case "admin-audit-logs":
      return "/admin/audit-logs";
  }
}

function defaultHomeForRole(role: string): string {
  const r = role.toUpperCase();
  if (r === "ADMIN") return "/admin/dashboard";
  if (r === "REVIEWER") return "/reviewer/dashboard";
  return "/app";
}

export default function App() {
  const [pathname, setPathname] = useState<string>(() =>
    typeof window !== "undefined" ? normalizePathname(window.location.pathname) : "/"
  );
  const [user, setUser] = useState<AuthUser | null>(() => getStoredUser());
  const [authChecked, setAuthChecked] = useState(false);
  const [cases, setCases] = useState<Case[]>([]);
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [activeConversationId, setActiveConversationId] = useState<number | null>(null);
  const [threadIds, setThreadIds] = useState<number[]>([]);
  const [subject, setSubject] = useState("General");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lastQuestion, setLastQuestion] = useState("");
  const [lastOptions, setLastOptions] = useState<Case["options"]>(null);
  const [lastContext, setLastContext] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [refreshStatus, setRefreshStatus] = useState<string | null>(null);
  const [activeExampleKey, setActiveExampleKey] = useState<string | null>(null);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [appSettings, setAppSettings] = useState<AppSettings | null>(null);
  const [alertLimits, setAlertLimits] = useState({ escPct: 40, backlog: 5, repeatLow: 3 });
  const [changePwOpen, setChangePwOpen] = useState(false);

  const navigateTo = useCallback((targetPath: string, replace = false) => {
    const next = normalizePathname(targetPath);
    const current = typeof window !== "undefined" ? normalizePathname(window.location.pathname) : next;
    const changed = current !== next;
    if (typeof window !== "undefined" && changed) {
      if (replace) {
        window.history.replaceState({}, "", next);
      } else {
        window.history.pushState({}, "", next);
      }
    }
    setPathname(next);
    if (typeof window !== "undefined" && changed) {
      window.scrollTo(0, 0);
    }
  }, []);

  useEffect(() => {
    const onPopState = () => {
      setPathname(normalizePathname(window.location.pathname));
    };
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, []);

  const route = parseRoute(pathname);
  const { view, page } = route;
  const userRole = user?.role?.toUpperCase() || "";
  const canReview = userRole === "REVIEWER" || userRole === "ADMIN";
  const isAdmin = userRole === "ADMIN";

  const isAuthorizedForRoute =
    !route.requiredRole ||
    (route.requiredRole === "REVIEWER" && canReview) ||
    (route.requiredRole === "ADMIN" && isAdmin);

  const loadWorkspaceData = useCallback(async (activeUser: AuthUser): Promise<Case[] | null> => {
    try {
      const reviewerOrAdmin = activeUser.role === "REVIEWER" || activeUser.role === "ADMIN";
      const [caseList, settings, convList] = await Promise.all([
        reviewerOrAdmin ? api.listCases() : api.history(),
        api.getSettings(),
        api.listConversations().catch(() => [] as ConversationSummary[]),
      ]);
      setCases(caseList);
      setConversations(convList);
      setAppSettings(settings);
      setAlertLimits({
        escPct: settings.alert_esc_pct,
        backlog: settings.alert_backlog,
        repeatLow: settings.alert_repeat_low,
      });
      return caseList;
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        clearSession();
        setUser(null);
      }
      return null;
    }
  }, []);

  useEffect(() => {
    const token = getStoredToken();
    if (!token) {
      setAuthChecked(true);
      return;
    }
    api
      .me()
      .then((me) => {
        setUser(me);
        return loadWorkspaceData(me);
      })
      .catch(() => {
        clearSession();
        setUser(null);
      })
      .finally(() => setAuthChecked(true));
  }, [loadWorkspaceData]);

  // Periodically refresh pending/under_review case statuses so reviewer decisions appear automatically
  useEffect(() => {
    if (!user || view === "landing") return;
    const hasOpen = cases.some((c) => c.status === "pending" || c.status === "under_review");
    if (!hasOpen) return;
    const timer = window.setInterval(() => {
      loadWorkspaceData(user);
    }, 10000);
    return () => window.clearInterval(timer);
  }, [user, view, cases, loadWorkspaceData]);

  const handleAuthenticated = useCallback(
    (loggedInUser: AuthUser) => {
      setUser(loggedInUser);
      setThreadIds([]);
      setActiveConversationId(null);
      loadWorkspaceData(loggedInUser);
      navigateTo(defaultHomeForRole(loggedInUser.role), true);
    },
    [loadWorkspaceData, navigateTo]
  );

  const handleLogout = useCallback(async () => {
    const targetLogin =
      userRole === "ADMIN"
        ? "/admin/login"
        : userRole === "REVIEWER"
          ? "/reviewer/login"
          : "/login";
    try {
      await api.logout();
    } catch {
      /* ignore network failure during logout */
    }
    clearSession();
    setUser(null);
    setCases([]);
    setConversations([]);
    setActiveConversationId(null);
    setThreadIds([]);
    navigateTo(targetLogin, true);
  }, [navigateTo, userRole]);

  const reload = useCallback(async () => {
    if (!user) return;
    await loadWorkspaceData(user);
  }, [user, loadWorkspaceData]);

  const doAsk = useCallback(
    async (question: string, options: Case["options"], subj: string, context?: string | null) => {
      if (!user) return;
      setPending(true);
      setError(null);
      setLastQuestion(question);
      setLastOptions(options);
      setLastContext(context ?? null);
      try {
        const conversationHistory =
          !options && !context
            ? threadIds
                .map((id) => cases.find((c) => c.id === id))
                .filter((c): c is Case => Boolean(c))
                .slice(-5)
                .map((c) => ({
                  question: c.question,
                  answer: c.final_answer || c.tier2_answer || c.tier1_answer || "",
                  subject: c.subject,
                }))
            : undefined;
        const created = await api.ask({
          question,
          options,
          subject: subj,
          context,
          conversation_id: activeConversationId,
          conversation_history: conversationHistory?.length ? conversationHistory : undefined,
        });
        if (created.conversation_id) {
          setActiveConversationId(created.conversation_id);
        }
        setThreadIds((prev) => [...prev, created.id]);
        await loadWorkspaceData(user);
      } catch (err) {
        if (err instanceof ApiError && err.status === 401) {
          clearSession();
          setUser(null);
        } else if (err instanceof ApiError) {
          setError(err.message);
        } else {
          setError(
            `Could not reach the ConfiRoute backend API (${API_BASE || "VITE_API_BASE_URL not configured"}).`
          );
        }
      } finally {
        setPending(false);
        setActiveExampleKey(null);
      }
    },
    [user, loadWorkspaceData, threadIds, cases, activeConversationId]
  );

  const handleNewConversation = useCallback(() => {
    setActiveConversationId(null);
    setThreadIds([]);
    setError(null);
  }, []);

  const handleSelectConversation = useCallback(async (conversationId: number) => {
    try {
      setError(null);
      const detail = await api.getConversation(conversationId);
      setActiveConversationId(detail.id);
      setThreadIds(detail.cases.map((c) => c.id));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not load conversation.");
    }
  }, []);

  const handleRequestReview = useCallback(
    async (caseId: number) => {
      await api.requestCaseReview(caseId);
      await reload();
    },
    [reload]
  );

  const handleAsk = (q: string, opts: Case["options"], context?: string | null) => {
    doAsk(q, opts, subject, context);
  };

  const handleExample = (presetKey: string) => {
    const p = EXAMPLES.find((x) => x.key === presetKey);
    if (!p || pending) return;
    setSubject(p.subject);
    setActiveExampleKey(presetKey);
    if (pathname !== "/app") {
      navigateTo("/app");
    }
    setMobileOpen(false);
    void doAsk(p.question, p.options, p.subject);
  };

  const handleRetry = () => {
    if (!lastQuestion) return;
    doAsk(lastQuestion, lastOptions, subject, lastContext);
  };

  const handleRefresh = async () => {
    if (!user || refreshing) return;
    setRefreshing(true);
    setRefreshStatus(null);
    try {
      const [statusInfo, refreshedCases] = await Promise.all([
        api.ready().catch(() => api.health()),
        loadWorkspaceData(user),
      ]);
      const kbPart =
        "kb_documents" in statusInfo && typeof statusInfo.kb_documents === "number"
          ? ` · ${statusInfo.kb_documents.toLocaleString()} KB docs`
          : "";
      const casePart = Array.isArray(refreshedCases) ? `${refreshedCases.length} cases` : "synced";
      setRefreshStatus(`Online (${casePart}${kbPart})`);
    } catch {
      setRefreshStatus("Sync failed — backend unreachable");
    } finally {
      setRefreshing(false);
    }
  };

  const handleReview = async (
    id: number,
    decision: "approve" | "edit" | "reject",
    edited: string | null,
    note: string,
    rejectionReason?: string | null
  ) => {
    await api.submitReview(id, decision, edited, note, rejectionReason);
    await reload();
  };

  const handleUpdateSettings = async (updates: Partial<AppSettings>) => {
    const updated = await api.updateSettings(updates);
    setAppSettings(updated);
  };

  const handleSetPage = useCallback(
    (nextPage: PageKey) => {
      navigateTo(pageToPath(nextPage));
    },
    [navigateTo]
  );

  // Redirect already-signed-in users away from login/register routes to their portal home
  useEffect(() => {
    if (user && view === "login") {
      navigateTo(defaultHomeForRole(user.role), true);
    }
  }, [user, view, navigateTo]);

  // 1. Landing page is always rendered at "/"
  if (view === "landing") {
    return (
      <LandingPage
        onOpenApp={() => navigateTo(user ? defaultHomeForRole(user.role) : "/login")}
        isSignedIn={Boolean(user)}
      />
    );
  }

  // 2. Wait for token verification before rendering protected portals
  if (!authChecked) {
    return (
      <div
        className="flex min-h-screen items-center justify-center"
        style={{ background: "var(--paper)", color: "var(--muted)" }}
      >
        Loading ConfiRoute…
      </div>
    );
  }

  // 3. Unauthenticated users see the portal-aware sign-in page
  if (!user) {
    return (
      <AuthPage
        initialPortal={route.portal}
        initialMode={route.authMode}
        lockedPortal={route.lockedPortal}
        onAuthenticated={handleAuthenticated}
        onNavigate={(p) => navigateTo(p)}
        onBackToLanding={() => navigateTo("/")}
      />
    );
  }

  const thread: Case[] = threadIds
    .map((id) => cases.find((c) => c.id === id))
    .filter((c): c is Case => !!c);

  const waitingCount = cases.filter((c) => c.status === "pending" || c.status === "under_review").length;
  const myReviewPendingCount = cases.filter(
    (c) => c.user_id === user.id && (c.status === "pending" || c.status === "under_review")
  ).length;

  return (
    <div className="min-h-screen min-w-0" style={{ background: "var(--paper)" }}>
      <a href="#main-content" className="skip-link">
        Skip to main content
      </a>
      <Sidebar
        user={user}
        onLogout={handleLogout}
        onOpenChangePassword={() => setChangePwOpen(true)}
        onGoHome={() => navigateTo("/")}
        page={page}
        setPage={handleSetPage}
        waitingCount={canReview ? waitingCount : 0}
        myReviewPendingCount={myReviewPendingCount}
        subject={subject}
        setSubject={setSubject}
        onExample={handleExample}
        pending={pending}
        activeExampleKey={activeExampleKey}
        onRefresh={handleRefresh}
        refreshing={refreshing}
        refreshStatus={refreshStatus}
        alertLimits={alertLimits}
        setAlertLimits={setAlertLimits}
        appSettings={appSettings}
        onSaveThresholdSettings={handleUpdateSettings}
        mobileOpen={mobileOpen}
        setMobileOpen={setMobileOpen}
      />

      <main
        id="main-content"
        tabIndex={-1}
        className="min-w-0 max-w-full px-4 pb-10 pt-6 sm:px-6 md:ml-[260px] lg:px-10"
        style={{ overflowX: "clip" }}
      >
        {!isAuthorizedForRoute ? (
          <div
            className="mx-auto mt-10 max-w-[580px] bg-white p-7 text-center"
            style={{ border: "1px solid var(--red)", borderRadius: 16 }}
            role="alert"
          >
            <ShieldAlert size={36} className="mx-auto mb-3" style={{ color: "var(--red)" }} aria-hidden="true" />
            <h1 className="font-serif-display text-[26px]" style={{ color: "var(--ink)" }}>
              Access Denied
            </h1>
            <p className="mt-2 text-[15px]" style={{ color: "var(--muted)" }}>
              Your current role (<strong>{user.role}</strong>) is not authorized to view this portal page.
            </p>
            <button
              type="button"
              onClick={() => navigateTo(defaultHomeForRole(user.role), true)}
              className="mt-5 rounded-[10px] px-5 text-[14px] font-semibold"
              style={{ background: "var(--teal)", color: "#fff", minHeight: 44 }}
            >
              Return to your portal
            </button>
          </div>
        ) : (
          <>
            {page === "chat" && (
              <ChatPage
                thread={thread}
                history={cases.filter((c) => c.user_id === user.id)}
                conversations={conversations}
                activeConversationId={activeConversationId}
                pending={pending}
                error={error}
                onAsk={handleAsk}
                onRetry={handleRetry}
                onNewConversation={handleNewConversation}
                onSelectConversation={handleSelectConversation}
                onRequestReview={handleRequestReview}
                lastQuestion={lastQuestion}
              />
            )}
            {page === "profile" && (
              <ProfilePage
                user={user}
                cases={cases.filter((c) => c.user_id === user.id)}
                onOpenChangePassword={() => setChangePwOpen(true)}
                onOpenChat={() => navigateTo("/app")}
                onOpenMyReviews={() => navigateTo("/my-reviews")}
              />
            )}
            {page === "my-reviews" && (
              <MyReviewsPage onOpenChat={() => navigateTo("/app")} />
            )}
            {page === "compare" && <SideBySidePage subject={subject} />}
            {page === "dashboard" && (
              <DashboardPage
                user={user}
                cases={cases.filter((c) => (userRole === "USER" ? c.user_id === user.id : true))}
                alertLimits={alertLimits}
                appSettings={appSettings}
                onUpdateSettings={handleUpdateSettings}
              />
            )}
            {page === "reviewer-dashboard" && canReview && (
              <ReviewerDashboardPage
                user={user}
                onOpenQueue={() => navigateTo("/reviewer/queue")}
                onCaseUpdated={reload}
              />
            )}
            {page === "queue" && canReview && (
              <ReviewQueuePage cases={cases} reviewer={user.name} onReview={handleReview} />
            )}
            {page === "admin-dashboard" && isAdmin && <AdminDashboardPage />}
            {page === "admin-users" && isAdmin && <AdminUsersPage currentUser={user} />}
            {page === "admin-reviewers" && isAdmin && (
              <AdminReviewersPage onOpenQueue={() => navigateTo("/reviewer/queue")} />
            )}
            {page === "admin-queries" && isAdmin && <AdminQueriesPage />}
            {page === "admin-settings" && isAdmin && (
              <AdminSettingsPage appSettings={appSettings} onUpdateSettings={handleUpdateSettings} />
            )}
            {page === "admin-audit-logs" && isAdmin && <AdminAuditLogsPage />}
          </>
        )}
      </main>

      <ChangePasswordModal
        open={(changePwOpen || Boolean(user.must_change_password)) && userRole === "USER"}
        forced={Boolean(user.must_change_password) && userRole === "USER"}
        onClose={() => setChangePwOpen(false)}
        onSuccess={async () => {
          setChangePwOpen(false);
          const refreshed = await api.me();
          setUser(refreshed);
        }}
      />
    </div>
  );
}
