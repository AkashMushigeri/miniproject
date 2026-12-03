import { useCallback, useEffect, useState } from "react";
import type { Case } from "./types";
import { mockBackend, PRESETS } from "./lib/mockBackend";
import Sidebar, { type PageKey } from "./components/Sidebar";
import ChatPage from "./pages/ChatPage";
import ReviewQueuePage from "./pages/ReviewQueuePage";
import SideBySidePage from "./pages/SideBySidePage";
import DashboardPage from "./pages/DashboardPage";

export default function App() {
  const [page, setPage] = useState<PageKey>("chat");
  const [cases, setCases] = useState<Case[]>(() => mockBackend.listCases());
  const [threadIds, setThreadIds] = useState<number[]>([]);
  const [subject, setSubject] = useState("General");
  const [reviewer, setReviewer] = useState("reviewer1");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lastQuestion, setLastQuestion] = useState("");
  const [lastOptions, setLastOptions] = useState<Case["options"]>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [alertLimits, setAlertLimits] = useState({ escPct: 40, backlog: 5, repeatLow: 3 });

  const reload = useCallback(() => {
    setCases(mockBackend.listCases());
  }, []);

  useEffect(() => {
    const unsub = mockBackend.subscribe(() => {
      setCases(mockBackend.listCases());
    });
    return unsub;
  }, []);

  const thread: Case[] = threadIds
    .map((id) => cases.find((c) => c.id === id))
    .filter((c): c is Case => !!c);

  const doAsk = useCallback(
    async (question: string, options: Case["options"], subj: string) => {
      setPending(true);
      setError(null);
      setLastQuestion(question);
      setLastOptions(options);
      try {
        // tiny simulated failure chance so the error state is reachable
        if (Math.random() < 0.03) {
          await new Promise((r) => setTimeout(r, 800));
          throw new Error("service unavailable");
        }
        const c = await mockBackend.ask(question, options, subj);
        setThreadIds((prev) => [...prev, c.id]);
        setCases(mockBackend.listCases());
      } catch {
        setError("service");
      } finally {
        setPending(false);
      }
    },
    []
  );

  const handleAsk = (q: string, opts: Case["options"]) => {
    doAsk(q, opts, subject);
  };

  const handleExample = (presetKey: string) => {
    const p = PRESETS.find((x) => x.key === presetKey);
    if (!p) return;
    setPage("chat");
    setMobileOpen(false);
    doAsk(p.question, p.options, p.subject);
  };

  const handleRetry = () => {
    if (!lastQuestion) return;
    doAsk(lastQuestion, lastOptions, subject);
  };

  const handleRefresh = async () => {
    setRefreshing(true);
    // simulate re-fetch delay
    await new Promise((r) => setTimeout(r, 600));
    reload();
    setRefreshing(false);
  };

  const handleReview = (
    id: number,
    decision: "approve" | "edit" | "reject",
    edited: string | null,
    note: string
  ) => {
    mockBackend.review(id, decision, edited, note, reviewer || "reviewer1");
    reload();
  };

  const handleSeed = () => {
    mockBackend.seed(40);
    reload();
  };

  const waitingCount = cases.filter((c) => c.status === "pending").length;

  return (
    <div className="min-h-screen min-w-0" style={{ background: "var(--paper)" }}>
      <a href="#main-content" className="skip-link">
        Skip to main content
      </a>
      <Sidebar
        page={page}
        setPage={setPage}
        waitingCount={waitingCount}
        subject={subject}
        setSubject={setSubject}
        onExample={handleExample}
        onRefresh={handleRefresh}
        refreshing={refreshing}
        reviewer={reviewer}
        setReviewer={setReviewer}
        alertLimits={alertLimits}
        setAlertLimits={setAlertLimits}
        onSeed={handleSeed}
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
            pending={pending}
            error={error}
            onAsk={handleAsk}
            onRetry={handleRetry}
            lastQuestion={lastQuestion}
          />
        )}
        {page === "queue" && (
          <ReviewQueuePage cases={cases} reviewer={reviewer} onReview={handleReview} />
        )}
        {page === "compare" && <SideBySidePage subject={subject} />}
        {page === "dashboard" && <DashboardPage cases={cases} alertLimits={alertLimits} />}
      </main>
    </div>
  );
}
