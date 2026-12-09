import { useCallback, useEffect, useState } from "react";
import type { AppSettings, AuthUser, Case } from "./types";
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
import LandingPage from "./pages/LandingPage";
import AuthPage from "./pages/AuthPage";
import ChatPage from "./pages/ChatPage";
import ReviewQueuePage from "./pages/ReviewQueuePage";
import SideBySidePage from "./pages/SideBySidePage";
import DashboardPage from "./pages/DashboardPage";

type RouteView = "landing" | "app" | "login";

function normalizePathname(raw: string): string {
  const cleaned = raw.replace(/\/+$/, "");
  return cleaned || "/";
}

function parseRoute(pathname: string): { view: RouteView; page: PageKey } {
  const p = normalizePathname(pathname);
  if (p === "/") return { view: "landing", page: "chat" };
  if (p === "/app" || p === "/chat") return { view: "app", page: "chat" };
  if (p === "/queue" || p === "/review") return { view: "app", page: "queue" };
  if (p === "/compare") return { view: "app", page: "compare" };
  if (p === "/dashboard") return { view: "app", page: "dashboard" };
  if (p === "/login" || p === "/register") return { view: "login", page: "chat" };
  return { view: "landing", page: "chat" };
}

function pageToPath(page: PageKey): string {
  switch (page) {
    case "chat":
      return "/app";
    case "queue":
      return "/queue";
    case "compare":
      return "/compare";
    case "dashboard":
      return "/dashboard";
  }
}

export default function App() {
  const [pathname, setPathname] = useState<string>(() =>
    typeof window !== "undefined" ? normalizePathname(window.location.pathname) : "/"
  );
  const [user, setUser] = useState<AuthUser | null>(() => getStoredUser());
  const [authChecked, setAuthChecked] = useState(false);
  const [cases, setCases] = useState<Case[]>([]);
  const [threadIds, setThreadIds] = useState<number[]>([]);
  const [subject, setSubject] = useState("General");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lastQuestion, setLastQuestion] = useState("");
  const [lastOptions, setLastOptions] = useState<Case["options"]>(null);
  const [lastContext, setLastContext] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [appSettings, setAppSettings] = useState<AppSettings | null>(null);
  const [alertLimits, setAlertLimits] = useState({ escPct: 40, backlog: 5, repeatLow: 3 });

  const navigateTo = useCallback((targetPath: string, replace = false) => {
    const next = normalizePathname(targetPath);
    if (typeof window !== "undefined" && normalizePathname(window.location.pathname) !== next) {
      if (replace) {
        window.history.replaceState({}, "", next);
      } else {
        window.history.pushState({}, "", next);
      }
    }
    setPathname(next);
    if (typeof window !== "undefined") {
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

  const { view, page: routePage } = parseRoute(pathname);
  const canReview = user?.role === "REVIEWER" || user?.role === "ADMIN";
  const page: PageKey = routePage === "queue" && user && !canReview ? "chat" : routePage;

  const loadWorkspaceData = useCallback(async (activeUser: AuthUser) => {
    try {
      const reviewerOrAdmin = activeUser.role === "REVIEWER" || activeUser.role === "ADMIN";
      const [caseList, settings] = await Promise.all([
        reviewerOrAdmin ? api.listCases() : api.history(),
        api.getSettings(),
      ]);
      setCases(caseList);
      setAppSettings(settings);
      setAlertLimits({
        escPct: settings.alert_esc_pct,
        backlog: settings.alert_backlog,
        repeatLow: settings.alert_repeat_low,
      });
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        clearSession();
        setUser(null);
      }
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

  // Periodically refresh pending case statuses so reviewer decisions appear automatically
  useEffect(() => {
    if (!user || view === "landing") return;
    const hasPending = cases.some((c) => c.status === "pending");
    if (!hasPending) return;
    const timer = window.setInterval(() => {
      loadWorkspaceData(user);
    }, 10000);
    return () => window.clearInterval(timer);
  }, [user, view, cases, loadWorkspaceData]);

  const handleAuthenticated = useCallback(
    (loggedInUser: AuthUser) => {
      setUser(loggedInUser);
      setThreadIds([]);
      loadWorkspaceData(loggedInUser);
      if (view === "login" || view === "landing") {
        navigateTo("/app", true);
      }
    },
    [loadWorkspaceData, navigateTo, view]
  );

  const handleLogout = useCallback(async () => {
    try {
      await api.logout();
    } catch {
      /* ignore network failure during logout */
    }
    clearSession();
    setUser(null);
    setCases([]);
    setThreadIds([]);
    navigateTo("/app", true);
  }, [navigateTo]);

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
          conversation_history: conversationHistory?.length ? conversationHistory : undefined,
        });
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
      }
    },
    [user, loadWorkspaceData, threadIds, cases]
  );

  const handleAsk = (q: string, opts: Case["options"], context?: string | null) => {
    doAsk(q, opts, subject, context);
  };

  const handleExample = (presetKey: string) => {
    const p = EXAMPLES.find((x) => x.key === presetKey);
    if (!p) return;
    navigateTo("/app");
    setMobileOpen(false);
    doAsk(p.question, p.options, p.subject);
  };

  const handleRetry = () => {
    if (!lastQuestion) return;
    doAsk(lastQuestion, lastOptions, subject, lastContext);
  };

  const handleRefresh = async () => {
    setRefreshing(true);
    await reload();
    setRefreshing(false);
  };

  const handleReview = async (
    id: number,
    decision: "approve" | "edit" | "reject",
    edited: string | null,
    note: string
  ) => {
    await api.submitReview(id, decision, edited, note);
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

  useEffect(() => {
    if (user && view === "login") {
      navigateTo("/app", true);
    }
  }, [user, view, navigateTo]);

  // 1. Landing page is always the first screen at "/"
  if (view === "landing") {
    return <LandingPage onOpenApp={() => navigateTo("/app")} isSignedIn={Boolean(user)} />;
  }

  // 2. App or Login views require auth check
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

  if (!user) {
    return (
      <AuthPage
        onAuthenticated={handleAuthenticated}
        onBackToLanding={() => navigateTo("/")}
      />
    );
  }

  const thread: Case[] = threadIds
    .map((id) => cases.find((c) => c.id === id))
    .filter((c): c is Case => !!c);

  const waitingCount = cases.filter((c) => c.status === "pending").length;

  return (
    <div className="min-h-screen min-w-0" style={{ background: "var(--paper)" }}>
      <a href="#main-content" className="skip-link">
        Skip to main content
      </a>
      <Sidebar
        user={user}
        onLogout={handleLogout}
        onGoHome={() => navigateTo("/")}
        page={page}
        setPage={handleSetPage}
        waitingCount={canReview ? waitingCount : 0}
        subject={subject}
        setSubject={setSubject}
        onExample={handleExample}
        onRefresh={handleRefresh}
        refreshing={refreshing}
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
        {page === "chat" && (
          <ChatPage
            thread={thread}
            history={cases}
            pending={pending}
            error={error}
            onAsk={handleAsk}
            onRetry={handleRetry}
            lastQuestion={lastQuestion}
          />
        )}
        {page === "queue" && canReview && (
          <ReviewQueuePage cases={cases} reviewer={user.name} onReview={handleReview} />
        )}
        {page === "compare" && <SideBySidePage subject={subject} />}
        {page === "dashboard" && (
          <DashboardPage
            user={user}
            cases={cases}
            alertLimits={alertLimits}
            appSettings={appSettings}
            onUpdateSettings={handleUpdateSettings}
          />
        )}
      </main>
    </div>
  );
}
