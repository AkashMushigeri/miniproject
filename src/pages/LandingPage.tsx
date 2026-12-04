import { useCallback, useEffect, useRef, useState } from "react";
import "../styles/landing.css";

interface LandingPageProps {
  onOpenApp: () => void;
  isSignedIn?: boolean;
}

interface DemoScenario {
  name: string;
  tone: "green" | "amber" | "red";
  q: string;
  sig: [number, string][];
  score: number;
  chip: string;
  chip2?: string;
  reason: string;
  ansLabel: string;
  answer: string;
}

const SCENARIOS: DemoScenario[] = [
  {
    name: "Direct answer",
    tone: "green",
    q: "Which vitamin deficiency causes scurvy?",
    sig: [
      [0.95, "Token probability"],
      [1.0, "Self-consistency"],
      [0.92, "Self-rated certainty"],
    ],
    score: 0.96,
    chip: "Answered directly",
    reason:
      "All three signals agree and the topic is low risk, so the answer is shown with its score.",
    ansLabel: "Answer",
    answer: "Vitamin C",
  },
  {
    name: "Re-check",
    tone: "amber",
    q: "A patient has chest pain and mild fever. What is the most likely cause?",
    sig: [
      [0.62, "Token probability"],
      [0.67, "Self-consistency"],
      [0.7, "Self-rated certainty"],
    ],
    score: 0.66,
    chip: "Re-checked by the stronger model",
    chip2: "Re-check was confident",
    reason:
      "The signals disagree slightly, so a stronger model re-checks the draft before anyone sees it.",
    ansLabel: "Answer after re-check",
    answer: "Pericarditis",
  },
  {
    name: "Human hold",
    tone: "red",
    q: "What is the maximum daily dose of paracetamol for an adult?",
    sig: [
      [0.94, "Token probability"],
      [1.0, "Self-consistency"],
      [0.95, "Self-rated certainty"],
    ],
    score: 0.96,
    chip: "Held for a human reviewer",
    reason:
      "The score is high, but the high-risk topic rule holds this answer for a person.",
    ansLabel: "Draft answer, held back",
    answer: "4 g per day in divided doses (draft)",
  },
];

const PIPE_STEPS = [
  "A medical question arrives, written in plain language.",
  "A small language model drafts an answer, cheaply and quickly.",
  "Token probability, self-consistency and self-rated certainty are measured.",
  "The three signals combine into one confidence score between 0 and 1.",
  "0.80 or higher: the answer is shown directly, marked with its score.",
  "0.50 to 0.79: a stronger model re-checks the draft before anyone sees it.",
  "Below 0.50, or any high-risk topic: a human reviewer decides.",
  "Every question, score and decision is logged on the dashboard.",
];

const NODE_AT = [0.02, 0.14, 0.27, 0.41, 0.58, 0.64, 0.7, 0.9];

const GAUGE_STATES = {
  green: {
    chip: "Green route",
    title: "Shown straight away",
    body: "All three signals agree and the topic is low risk, so the answer is shown with its score.",
  },
  amber: {
    chip: "Amber route",
    title: "A stronger model re-checks it first",
    body: "The draft is passed to a stronger model before anyone sees it. If the re-check is confident, the answer is shown.",
  },
  red: {
    chip: "Red route",
    title: "A person reviews it",
    body: "The answer is held in the reviewer queue until a person approves, corrects or rejects it.",
  },
};

function clamp(v: number, a: number, b: number) {
  return v < a ? a : v > b ? b : v;
}
function ramp(t: number, a: number, b: number) {
  return clamp((t - a) / (b - a), 0, 1);
}
function fade(t: number, a: number, b: number) {
  return clamp((t - a) / (b - a), 0, 1);
}
function easeOut(x: number) {
  return 1 - Math.pow(1 - x, 3);
}
function easeInOut(x: number) {
  return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;
}
function zoneOf(s: number): "red" | "amber" | "green" {
  return s < 0.5 ? "red" : s < 0.8 ? "amber" : "green";
}

function LandingGaugeSvg({
  score,
  needleAngleDeg,
  activeOpacity = 1,
  noNeedleTransition = false,
}: {
  score: number;
  needleAngleDeg?: number;
  activeOpacity?: number;
  noNeedleTransition?: boolean;
}) {
  const s = clamp(score, 0, 1);
  const z = zoneOf(s);
  const angle = needleAngleDeg !== undefined ? needleAngleDeg : 180 * s - 180;

  return (
    <svg
      className="lp-gauge-svg"
      viewBox="0 0 220 160"
      role="img"
      aria-label={`Confidence score ${s.toFixed(2)}, ${z} zone`}
    >
      <path
        className="lp-g-arc lp-g-red"
        d="M30 118 A80 80 0 0 1 110 38"
        opacity={z === "red" ? activeOpacity : 0.28}
      />
      <path
        className="lp-g-arc lp-g-amber"
        d="M110 38 A80 80 0 0 1 174.72 70.98"
        opacity={z === "amber" ? activeOpacity : 0.28}
      />
      <path
        className="lp-g-arc lp-g-green"
        d="M174.72 70.98 A80 80 0 0 1 190 118"
        opacity={z === "green" ? activeOpacity : 0.28}
      />
      <line className="lp-g-tick" x1="110" y1="29" x2="110" y2="17" />
      <line className="lp-g-tick" x1="182" y1="65.7" x2="191.7" y2="58.6" />
      <text className="lp-g-tick-l" x="110" y="13">
        0.50
      </text>
      <text className="lp-g-tick-l" x="192" y="52">
        0.80
      </text>
      <g
        className="lp-g-needle"
        style={{
          transform: `rotate(${angle.toFixed(2)}deg)`,
          transition: noNeedleTransition ? "none" : undefined,
        }}
      >
        <path d="M110 112.5 L172 118 L110 123.5 Z" />
      </g>
      <circle className="lp-g-hub" cx="110" cy="118" r="8" />
      <text className="lp-g-num" x="110" y="152">
        {s.toFixed(2)}
      </text>
    </svg>
  );
}

export default function LandingPage({ onOpenApp, isSignedIn = false }: LandingPageProps) {
  const [scrolled, setScrolled] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);

  // Reduced motion
  const [reduced, setReduced] = useState(() =>
    typeof window !== "undefined" && window.matchMedia
      ? window.matchMedia("(prefers-reduced-motion: reduce)").matches
      : false
  );
  useEffect(() => {
    if (!window.matchMedia) return;
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    const onChange = () => setReduced(mq.matches);
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, []);

  // Sticky nav border
  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 8);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  // Scroll reveals
  const rootRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const root = rootRef.current;
    if (!root) return;
    const els = Array.from(root.querySelectorAll(".lp-reveal"));
    if (reduced) {
      els.forEach((el) => el.classList.add("in"));
      return;
    }
    const io = new IntersectionObserver(
      (entries) => {
        entries.forEach((en) => {
          if (en.isIntersecting) {
            en.target.classList.add("in");
            io.unobserve(en.target);
          }
        });
      },
      { threshold: 0.2 }
    );
    els.forEach((el) => io.observe(el));
    return () => io.disconnect();
  }, [reduced]);

  // ============================================================
  // HERO — live demonstration card driven by one rAF clock
  // ============================================================
  const [scen, setScen] = useState(() => (reduced ? 2 : 0));
  const [clock, setClock] = useState(() => (reduced ? 6100 : 0));
  const [userPaused, setUserPaused] = useState(false);
  const [hovering, setHovering] = useState(false);
  const [offscreen, setOffscreen] = useState(false);
  const [hidden, setHidden] = useState(false);
  const [ended, setEnded] = useState(false);
  const cyclesRef = useRef(0);
  const scenRef = useRef(scen);
  scenRef.current = scen;
  const clockRef = useRef(clock);
  clockRef.current = clock;
  const demoCardRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const onVis = () => setHidden(document.hidden);
    document.addEventListener("visibilitychange", onVis);
    return () => document.removeEventListener("visibilitychange", onVis);
  }, []);

  useEffect(() => {
    const el = demoCardRef.current;
    if (!el || reduced) return;
    const io = new IntersectionObserver(
      (entries) => {
        setOffscreen(!entries[0].isIntersecting);
      },
      { threshold: 0.15 }
    );
    io.observe(el);
    return () => io.disconnect();
  }, [reduced]);

  const shouldPlay = !reduced && !userPaused && !hovering && !offscreen && !hidden && !ended;

  useEffect(() => {
    if (!shouldPlay) return;
    let rafId = 0;
    let lastTs = 0;
    const SCEN_LEN = 7000;

    const tick = (ts: number) => {
      if (!lastTs) lastTs = ts;
      const dt = Math.min(64, ts - lastTs);
      lastTs = ts;
      let nextClock = clockRef.current + dt;
      if (nextClock >= SCEN_LEN) {
        nextClock -= SCEN_LEN;
        let nextScen = scenRef.current + 1;
        if (nextScen > 2) {
          nextScen = 0;
          cyclesRef.current += 1;
          if (cyclesRef.current >= 3) {
            setEnded(true);
            setScen(0);
            setClock(6100);
            return;
          }
        }
        scenRef.current = nextScen;
        setScen(nextScen);
      }
      clockRef.current = nextClock;
      setClock(nextClock);
      rafId = requestAnimationFrame(tick);
    };

    rafId = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(rafId);
  }, [shouldPlay]);

  const togglePlay = () => {
    if (ended) {
      cyclesRef.current = 0;
      setEnded(false);
      setScen(0);
      setClock(0);
      setUserPaused(false);
      return;
    }
    setUserPaused((p) => !p);
  };

  const selectScenario = (i: number) => {
    cyclesRef.current = 0;
    setEnded(false);
    setScen(i);
    setClock(0);
  };

  // Compute current demo frame values purely from (scen, clock)
  const activeScen = SCENARIOS[scen];
  const t = reduced ? 6100 : clock;
  const stageOpacity = ended ? 1 : 1 - fade(t, 6200, 6440);
  const typedChars = Math.round(ramp(t, 0, 860) * activeScen.q.length);
  const shownQ = activeScen.q.slice(0, typedChars);
  const showCaret = !reduced && t > 0 && t < 1150;
  const scenChipOpacity = fade(t, 0, 240);

  const sigStates = activeScen.sig.map(([target, label], k) => {
    const rowOp = fade(t, 900 + k * 60, 900 + k * 60 + 240);
    const p = easeOut(ramp(t, 1500 + k * 200, 1500 + k * 200 + 600));
    const curVal = p >= 1 ? target : target * p;
    return { label, rowOp, fillScale: target * p, displayVal: curVal.toFixed(2) };
  });

  const gaugeIn = fade(t, 2700, 3000);
  const np = ramp(t, 2750, 3350);
  let needleAngle = -180;
  let shownScore = 0;
  if (t >= 2750) {
    if (np < 0.7) {
      const e = easeOut(np / 0.7);
      needleAngle = -180 + (180 * activeScen.score - 180 + 3 + 180) * e;
      shownScore = activeScen.score * e;
    } else {
      needleAngle = 180 * activeScen.score - 180 + 3 - 3 * easeInOut((np - 0.7) / 0.3);
      shownScore = np < 1 ? activeScen.score * easeOut(np) : activeScen.score;
    }
  }
  if (scen === 1 && t >= 4600) {
    const recheck = easeOut(ramp(t, 4600, 5200));
    const targetAngle = 180 * 0.88 - 180;
    needleAngle = needleAngle + (targetAngle - (180 * activeScen.score - 180)) * recheck;
    shownScore = activeScen.score + (0.88 - activeScen.score) * recheck;
  }
  const clampedShown = clamp(shownScore, 0, 1);
  const pulse =
    t >= 3500 && t <= 3900 ? 1 - 0.3 * Math.sin(Math.PI * ((t - 3500) / 400)) : 1;

  const verdictIn = fade(t, 3500, 3740);
  const tintOp =
    scen === 2 ? 0.55 * fade(t, 3540, 3780) : 0.45 * fade(t, 3540, 3780);
  const ansIn =
    scen === 0
      ? fade(t, 4500, 4740)
      : scen === 1
        ? fade(t, 5380, 5620)
        : fade(t, 5300, 5540);
  const swappedChip = scen === 1 && t >= 5300;
  const verdictChipClass = swappedChip
    ? "lp-verdict-chip lp-chip-green"
    : `lp-verdict-chip lp-chip-${activeScen.tone}`;
  const verdictChipLabel = swappedChip
    ? activeScen.chip2 || activeScen.chip
    : activeScen.chip;

  // ============================================================
  // PIPELINE — scroll-linked SVG draw
  // ============================================================
  const pipeScrollRef = useRef<HTMLDivElement>(null);
  const pipeLinkRefs = useRef<(SVGPathElement | null)[]>([]);
  const [pipeActiveNode, setPipeActiveNode] = useState(0);
  const [pipeLitLinks, setPipeLitLinks] = useState<boolean[]>(() =>
    Array(9).fill(false)
  );
  const [pipeOffsets, setPipeOffsets] = useState<number[]>(() => Array(9).fill(200));
  const linkLensRef = useRef<number[]>(Array(9).fill(200));

  useEffect(() => {
    linkLensRef.current = pipeLinkRefs.current.map((p) => {
      if (!p) return 200;
      try {
        return p.getTotalLength();
      } catch {
        return 200;
      }
    });
  }, []);

  useEffect(() => {
    const updatePipe = () => {
      if (reduced || window.innerWidth <= 900) {
        setPipeOffsets(Array(9).fill(0));
        setPipeLitLinks(Array(9).fill(true));
        setPipeActiveNode(7);
        return;
      }
      const el = pipeScrollRef.current;
      if (!el) return;
      const r = el.getBoundingClientRect();
      const total = r.height - window.innerHeight;
      const p = clamp(-r.top / (total > 0 ? total : 1), 0, 1);

      const groups = [0, 1, 2, 3, 3, 3, 4, 4, 4];
      const nextOffsets: number[] = [];
      const nextLit: boolean[] = [];
      for (let i = 0; i < 9; i++) {
        const g = groups[i];
        let a = 0;
        let b = 1;
        if (g <= 2) {
          a = g * 0.16;
          b = a + 0.18;
        } else if (g === 3) {
          a = 0.56;
          b = 0.82;
        } else {
          a = 0.84;
          b = 1.0;
        }
        const lp = easeInOut(clamp((p - a) / (b - a), 0, 1));
        nextOffsets.push(Number((linkLensRef.current[i] * (1 - lp)).toFixed(2)));
        nextLit.push(lp > 0.98);
      }
      let active = 0;
      for (let n = 0; n < NODE_AT.length; n++) {
        if (p >= NODE_AT[n]) active = n;
      }
      setPipeOffsets(nextOffsets);
      setPipeLitLinks(nextLit);
      setPipeActiveNode(active);
    };

    let ticking = false;
    const onScroll = () => {
      if (ticking) return;
      ticking = true;
      requestAnimationFrame(() => {
        ticking = false;
        updatePipe();
      });
    };
    updatePipe();
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onScroll);
    return () => {
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", onScroll);
    };
  }, [reduced]);

  // ============================================================
  // THREE SIGNALS — micro demos
  // ============================================================
  const sigRef = useRef<HTMLDivElement>(null);
  const [sigAnimTick, setSigAnimTick] = useState(0);
  const [sdNum, setSdNum] = useState(() => (reduced ? 78 : 0));
  const [sdProgress, setSdProgress] = useState(() => (reduced ? 0.78 : 0));
  const [barsActive, setBarsActive] = useState(() => reduced);
  const [dotsActive, setDotsActive] = useState(() => reduced);

  const triggerSignals = useCallback(() => {
    setBarsActive(false);
    setDotsActive(false);
    setSigAnimTick((n) => n + 1);
  }, []);

  useEffect(() => {
    const el = sigRef.current;
    if (!el || reduced) return;
    const io = new IntersectionObserver(
      (entries) => {
        if (entries[0].isIntersecting) {
          triggerSignals();
          io.disconnect();
        }
      },
      { threshold: 0.25 }
    );
    io.observe(el);
    return () => io.disconnect();
  }, [reduced, triggerSignals]);

  useEffect(() => {
    if (reduced || sigAnimTick === 0) return;
    const id1 = requestAnimationFrame(() => {
      setBarsActive(true);
      setDotsActive(true);
    });
    let raf = 0;
    let start: number | null = null;
    const step = (ts: number) => {
      if (start === null) start = ts;
      const p = clamp((ts - start) / 900, 0, 1);
      const e = easeOut(p);
      setSdProgress(0.78 * e);
      setSdNum(Math.round(78 * e));
      if (p < 1) raf = requestAnimationFrame(step);
      else setSdNum(78);
    };
    raf = requestAnimationFrame(step);
    return () => {
      cancelAnimationFrame(id1);
      cancelAnimationFrame(raf);
    };
  }, [sigAnimTick, reduced]);

  // ============================================================
  // TRY THE GAUGE
  // ============================================================
  const [playVal, setPlayVal] = useState(66);
  const [riskChecked, setRiskChecked] = useState(false);
  const [isDraggingGauge, setIsDraggingGauge] = useState(false);

  const playScore = playVal / 100;
  const playZone: "red" | "amber" | "green" = riskChecked ? "red" : zoneOf(playScore);
  const playState = GAUGE_STATES[playZone];

  // ============================================================
  // COMPARE — drag to split
  // ============================================================
  const splitRef = useRef<HTMLDivElement>(null);
  const [splitP, setSplitP] = useState(50);
  const [splitWidth, setSplitWidth] = useState(800);
  const splitDragRef = useRef(false);

  useEffect(() => {
    const measure = () => {
      if (splitRef.current) setSplitWidth(splitRef.current.clientWidth);
    };
    measure();
    window.addEventListener("resize", measure);
    if (document.fonts && document.fonts.ready) {
      document.fonts.ready.then(measure);
    }
    return () => window.removeEventListener("resize", measure);
  }, []);

  useEffect(() => {
    const el = splitRef.current;
    if (!el || reduced) return;
    const io = new IntersectionObserver(
      (entries) => {
        if (!entries[0].isIntersecting) return;
        io.disconnect();
        const keys = [
          [0, 50],
          [420, 30],
          [900, 70],
          [1200, 50],
        ];
        let t0: number | null = null;
        const step = (ts: number) => {
          if (t0 === null) t0 = ts;
          const e = ts - t0;
          if (e >= 1200) {
            setSplitP(50);
            return;
          }
          let i = 0;
          while (i < keys.length - 2 && e > keys[i + 1][0]) i++;
          const a = keys[i];
          const b = keys[i + 1];
          const p = easeInOut(clamp((e - a[0]) / (b[0] - a[0]), 0, 1));
          setSplitP(a[1] + (b[1] - a[1]) * p);
          requestAnimationFrame(step);
        };
        requestAnimationFrame(step);
      },
      { threshold: 0.25 }
    );
    io.observe(el);
    return () => io.disconnect();
  }, [reduced]);

  const splitFromPointer = (clientX: number) => {
    const el = splitRef.current;
    if (!el) return;
    const r = el.getBoundingClientRect();
    setSplitP(clamp(((clientX - r.left) / r.width) * 100, 0, 100));
  };

  // ============================================================
  // REVIEWER QUEUE + DASHBOARD PREVIEW
  // ============================================================
  const reviewGridRef = useRef<HTMLDivElement>(null);
  const [previewApproved, setPreviewApproved] = useState(false);
  const [previewAnimated, setPreviewAnimated] = useState(() => reduced);

  useEffect(() => {
    const el = reviewGridRef.current;
    if (!el || reduced) return;
    const io = new IntersectionObserver(
      (entries) => {
        if (!entries[0].isIntersecting) return;
        io.disconnect();
        setPreviewAnimated(true);
        const timer = window.setTimeout(() => setPreviewApproved(true), 1200);
        return () => window.clearTimeout(timer);
      },
      { threshold: 0.25 }
    );
    io.observe(el);
    return () => io.disconnect();
  }, [reduced]);

  const triggerPreviewApprove = () => {
    setPreviewApproved(false);
    window.setTimeout(() => setPreviewApproved(true), 180);
  };

  const scrollToSection = (e: React.MouseEvent<HTMLAnchorElement>, id: string) => {
    e.preventDefault();
    setMenuOpen(false);
    const target = document.getElementById(id);
    if (!target) return;
    if (reduced) target.scrollIntoView();
    else target.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  const handleOpenAppClick = (e: React.MouseEvent<HTMLAnchorElement | HTMLButtonElement>) => {
    e.preventDefault();
    setMenuOpen(false);
    onOpenApp();
  };

  const pipeLinkDefs = [
    { cls: "lp-pipe-link", d: "M178 96 H224" },
    { cls: "lp-pipe-link", d: "M388 96 H434" },
    { cls: "lp-pipe-link", d: "M598 96 H644" },
    { cls: "lp-pipe-link b-green", d: "M808 96 H830 V36 H854" },
    { cls: "lp-pipe-link b-amber", d: "M808 96 H854" },
    { cls: "lp-pipe-link b-red", d: "M808 96 H830 V156 H854" },
    { cls: "lp-pipe-link", d: "M1018 36 H1042 V96 H1066" },
    { cls: "lp-pipe-link", d: "M1018 96 H1066" },
    { cls: "lp-pipe-link", d: "M1018 156 H1042 V96 H1066" },
  ];

  const pipeNodeDefs = [
    { x: 14, y: 69, tx: 96, ty: 102, label: "Question" },
    { x: 224, y: 69, tx: 306, ty: 102, label: "Small model" },
    { x: 434, y: 69, tx: 516, ty: 102, label: "Three signals" },
    { x: 644, y: 69, tx: 726, ty: 102, label: "Router" },
    { x: 854, y: 9, tx: 936, ty: 42, label: "Direct answer" },
    { x: 854, y: 69, tx: 936, ty: 102, label: "Stronger model" },
    { x: 854, y: 129, tx: 936, ty: 162, label: "Human review" },
    { x: 1066, y: 69, tx: 1148, ty: 102, label: "Logged" },
  ];

  const openAppLabel = isSignedIn ? "Open the app" : "Open the app";

  return (
    <div className="lp-root" ref={rootRef}>
      {/* ============ NAV ============ */}
      <header className={`lp-nav${scrolled ? " scrolled" : ""}`} id="nav">
        <div className="lp-wrap lp-nav-in">
          <a href="#top" className="lp-brand" onClick={(e) => scrollToSection(e, "top")}>
            ConfiRoute
          </a>
          <button
            type="button"
            className="lp-icon-btn lp-nav-toggle"
            aria-label={menuOpen ? "Close menu" : "Open menu"}
            aria-expanded={menuOpen}
            onClick={() => setMenuOpen((o) => !o)}
          >
            <svg viewBox="0 0 16 16" aria-hidden="true">
              <rect y="2" width="16" height="2" />
              <rect y="7" width="16" height="2" />
              <rect y="12" width="16" height="2" />
            </svg>
          </button>
          <nav className={`lp-nav-links${menuOpen ? " open" : ""}`} aria-label="Main">
            <a className="lp-nav-link" href="#how" onClick={(e) => scrollToSection(e, "how")}>
              How it works
            </a>
            <a className="lp-nav-link" href="#compare" onClick={(e) => scrollToSection(e, "compare")}>
              Compare
            </a>
            <a className="lp-nav-link" href="#gauge" onClick={(e) => scrollToSection(e, "gauge")}>
              Try the gauge
            </a>
            <a className="lp-nav-link" href="#team" onClick={(e) => scrollToSection(e, "team")}>
              Team
            </a>
            <a className="lp-btn lp-btn-primary lp-nav-menu-cta" href="/app" onClick={handleOpenAppClick}>
              {openAppLabel}
            </a>
          </nav>
          <a className="lp-btn lp-btn-primary lp-nav-cta" href="/app" onClick={handleOpenAppClick}>
            {openAppLabel}
          </a>
        </div>
      </header>

      <main id="top">
        {/* ============ HERO ============ */}
        <section className="lp-hero">
          <div className="lp-wrap lp-hero-grid">
            <div>
              <h1>
                AI that knows when
                <br />
                it isn’t sure.
              </h1>
              <p className="lp-hero-sub">
                ConfiRoute sits on top of language models, scores how certain every medical answer is, and sends the doubtful ones to a human reviewer.
              </p>
              <div className="lp-hero-cta">
                <a className="lp-btn lp-btn-primary" href="/app" onClick={handleOpenAppClick}>
                  {openAppLabel}
                </a>
                <a className="lp-btn lp-btn-ghost" href="#how" onClick={(e) => scrollToSection(e, "how")}>
                  See how it works
                </a>
              </div>
              <p className="lp-hero-note">
                Research prototype on exam-style questions. Not medical advice.
              </p>
            </div>

            {/* live routing demonstration card */}
            <div
              ref={demoCardRef}
              className={`lp-demo-card${shouldPlay ? " lp-playing" : ""}`}
              data-tone={activeScen.tone}
              onPointerEnter={() => setHovering(true)}
              onPointerLeave={() => setHovering(false)}
              onFocus={() => setHovering(true)}
              onBlur={() => setHovering(false)}
            >
              <div className="lp-demo-tint" style={{ opacity: tintOp }} />
              <div className="lp-demo-inner" style={{ opacity: stageOpacity }}>
                <div className="lp-demo-top">
                  <div className="lp-demo-q">
                    <span>{shownQ}</span>
                    <span className="lp-caret" style={{ opacity: showCaret ? 1 : 0 }} />
                  </div>
                  <span
                    className={`lp-chip lp-chip-${activeScen.tone}`}
                    style={{ opacity: scenChipOpacity }}
                  >
                    {activeScen.name}
                  </span>
                </div>

                <div className="lp-demo-body">
                  <div>
                    {sigStates.map((sig, idx) => (
                      <div className="lp-sig" key={idx} style={{ opacity: sig.rowOp }}>
                        <div className="lp-sig-l">
                          <span>{sig.label}</span>
                          <span className="lp-sig-v">{sig.displayVal}</span>
                        </div>
                        <div className="lp-sig-track">
                          <div
                            className="lp-sig-fill"
                            style={{ transform: `scaleX(${sig.fillScale.toFixed(4)})` }}
                          />
                        </div>
                      </div>
                    ))}
                  </div>
                  <div className="lp-demo-gauge" style={{ opacity: gaugeIn }}>
                    <LandingGaugeSvg
                      score={clampedShown}
                      needleAngleDeg={needleAngle}
                      activeOpacity={pulse}
                      noNeedleTransition
                    />
                  </div>
                </div>

                <div
                  className="lp-demo-verdict"
                  style={{
                    opacity: verdictIn,
                    transform: `translateY(${(8 * (1 - verdictIn)).toFixed(2)}px)`,
                  }}
                >
                  <span className={verdictChipClass}>
                    <span className="lp-dot" />
                    <span>{verdictChipLabel}</span>
                  </span>
                  <p className="lp-verdict-reason">{activeScen.reason}</p>
                </div>

                <div
                  className="lp-demo-answer"
                  style={{
                    opacity: ansIn,
                    transform: `translateY(${(8 * (1 - ansIn)).toFixed(2)}px)`,
                  }}
                >
                  <span className="lp-ans-label">{activeScen.ansLabel}</span>
                  <span className="lp-ans-text">{activeScen.answer}</span>
                </div>

                <div className="lp-demo-extra">
                  {scen === 0 && (
                    <div className="lp-rev" style={{ opacity: fade(t, 4300, 4540) }}>
                      <svg className="lp-check" viewBox="0 0 28 28" aria-hidden="true">
                        <circle
                          className="lp-check-c"
                          cx="14"
                          cy="14"
                          r="12"
                          style={{
                            strokeDashoffset: (76 * (1 - easeOut(ramp(t, 4300, 4820)))).toFixed(2),
                          }}
                        />
                        <path
                          className="lp-check-p"
                          d="M8 14.5 L12.5 19 L20 10"
                          style={{
                            strokeDashoffset: (22 * (1 - easeOut(ramp(t, 4300, 4820)))).toFixed(2),
                          }}
                        />
                      </svg>
                      <span className="lp-rev-t">Low-risk answer shown directly</span>
                    </div>
                  )}
                  {scen === 1 && (
                    <>
                      <div className="lp-mini" style={{ opacity: fade(t, 4300, 4540) }}>
                        <span className="lp-mini-node">Small model</span>
                        <span className="lp-mini-arrow">
                          <svg viewBox="0 0 80 24" aria-hidden="true">
                            <path className="lp-mini-line" d="M4 12 H70" />
                            <path className="lp-mini-head" d="M62 6 L72 12 L62 18" />
                            <circle
                              className="lp-mini-dot"
                              cx="6"
                              cy="12"
                              r="4"
                              style={{ opacity: 1 }}
                              transform={`translate(${(64 * easeOut(ramp(t, 4500, 5100))).toFixed(2)}, 0)`}
                            />
                          </svg>
                        </span>
                        <span className="lp-mini-node">Stronger model</span>
                      </div>
                      <span className="lp-rev-t" style={{ opacity: fade(t, 4300, 4540) }}>
                        Re-checking the draft
                      </span>
                    </>
                  )}
                  {scen === 2 && (
                    <>
                      <span
                        className="lp-tag-risk"
                        style={{
                          opacity: fade(t, 3620, 3760),
                          transform: `scale(${(1.15 - 0.15 * easeOut(ramp(t, 3620, 3860))).toFixed(3)})`,
                        }}
                      >
                        <span className="lp-dot" />
                        High-risk topic rule applied
                      </span>
                      <div
                        className="lp-rev"
                        style={{
                          opacity: fade(t, 4900, 5140),
                          transform: `translateX(${(-10 * (1 - fade(t, 4900, 5140))).toFixed(2)}px)`,
                        }}
                      >
                        <span className="lp-rev-av">R</span>
                        <span className="lp-rev-t">Reviewer approved the draft</span>
                      </div>
                    </>
                  )}
                </div>
              </div>

              <div className="lp-demo-foot">
                <span className="lp-small">Demonstration example (predefined)</span>
                <div className="lp-demo-controls">
                  <button
                    type="button"
                    className="lp-icon-btn"
                    aria-pressed={!shouldPlay}
                    aria-label={shouldPlay ? "Pause the demo loop" : "Play the demo loop"}
                    onClick={togglePlay}
                  >
                    <svg viewBox="0 0 16 16" aria-hidden="true">
                      {shouldPlay ? (
                        <>
                          <rect x="3" y="2" width="3.5" height="12" />
                          <rect x="9.5" y="2" width="3.5" height="12" />
                        </>
                      ) : (
                        <path d="M3 2 L14 8 L3 14 Z" />
                      )}
                    </svg>
                  </button>
                  {[0, 1, 2].map((i) => (
                    <button
                      key={i}
                      type="button"
                      className="lp-dot-btn"
                      aria-label={`Show scenario ${i + 1}`}
                      aria-current={scen === i ? "true" : "false"}
                      onClick={() => selectScenario(i)}
                    />
                  ))}
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* ============ PROBLEM ============ */}
        <section className="lp-problem" id="problem">
          <div className="lp-wrap">
            <span className="lp-eyebrow lp-reveal">The problem</span>
            <h2 className="lp-h2 lp-reveal">A confident wrong answer is the dangerous kind.</h2>
            <p className="lp-lede lp-reveal" style={{ marginTop: 18 }}>
              Both answers below come from the same model, in the same tone, with the same certainty. One of them is wrong.
            </p>

            <div className="lp-compare-answers lp-reveal" style={{ marginTop: 28 }}>
              <article className="lp-ans-card">
                <div className="lp-dash-wrap">
                  <svg className="lp-dash-frame" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
                    <rect x="1" y="1" width="98" height="98" rx="3" />
                  </svg>
                </div>
                <div className="lp-ans-meta">Plain chatbot, answer 1 (illustration)</div>
                <p className="lp-ans-body">
                  “The vessel is the Meridian canal, first charted in 1841. It carries the northern trade route during the dry season.”
                </p>
              </article>
              <article className="lp-ans-card">
                <div className="lp-dash-wrap">
                  <svg className="lp-dash-frame" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
                    <rect x="1" y="1" width="98" height="98" rx="3" />
                  </svg>
                </div>
                <div className="lp-ans-meta">Plain chatbot, answer 2 (illustration)</div>
                <p className="lp-ans-body">
                  “The vessel is the Meridian canal, opened in 1902. It carries the southern trade route throughout the year.”
                </p>
              </article>
            </div>

            <p className="lp-problem-caption lp-reveal">You cannot tell which one is wrong.</p>

            <div className="lp-gauge-pair lp-reveal">
              <div className="lp-gauge-cell">
                <LandingGaugeSvg score={0.91} />
                <div>
                  <div className="lp-gc-label">Answer 1</div>
                  <span className="lp-gc-state" style={{ color: "var(--green)" }}>
                    Shown straight away
                  </span>
                </div>
              </div>
              <div className="lp-gauge-cell">
                <LandingGaugeSvg score={0.31} />
                <div>
                  <div className="lp-gc-label">Answer 2</div>
                  <span className="lp-gc-state" style={{ color: "var(--red)" }}>
                    Held for a human reviewer
                  </span>
                </div>
              </div>
            </div>

            <p className="lp-problem-caption lp-reveal" style={{ marginTop: 28 }}>
              ConfiRoute can.
            </p>
          </div>
        </section>

        {/* ============ HOW IT WORKS (ink) ============ */}
        <section className="lp-ink-band" id="how">
          <div className="lp-pipe-scroll" ref={pipeScrollRef}>
            <div className="lp-pipe-sticky">
              <div className="lp-wrap">
                <span className="lp-eyebrow">How it works</span>
                <h2 className="lp-h2" style={{ color: "#fff" }}>
                  One question, scored, routed and logged.
                </h2>

                <svg
                  className="lp-pipe-svg"
                  viewBox="0 0 1240 200"
                  role="img"
                  aria-label="Pipeline: question, small model, three signals, router, then direct answer, stronger model or human review, then logged."
                >
                  <g>
                    {pipeLinkDefs.map((ld, i) => {
                      const len = linkLensRef.current[i] || 200;
                      return (
                        <path
                          key={i}
                          ref={(el) => {
                            pipeLinkRefs.current[i] = el;
                          }}
                          className={`${ld.cls}${pipeLitLinks[i] ? " lit" : ""}`}
                          d={ld.d}
                          style={{
                            strokeDasharray: `${len} ${len}`,
                            strokeDashoffset: pipeOffsets[i] ?? 0,
                          }}
                        />
                      );
                    })}
                  </g>
                  {pipeNodeDefs.map((nd, idx) => (
                    <g
                      key={nd.label}
                      className={`lp-pipe-node${idx <= pipeActiveNode ? " lit" : ""}`}
                    >
                      <rect x={nd.x} y={nd.y} width="164" height="54" rx="10" />
                      <text x={nd.tx} y={nd.ty}>
                        {nd.label}
                      </text>
                    </g>
                  ))}
                </svg>

                <div className="lp-pipe-explain">
                  <p>{PIPE_STEPS[pipeActiveNode]}</p>
                </div>

                <div className="lp-pipe-mobile">
                  {[
                    ["01", "Question", PIPE_STEPS[0]],
                    ["02", "Small model", PIPE_STEPS[1]],
                    ["03", "Three signals", PIPE_STEPS[2]],
                    ["04", "Router", PIPE_STEPS[3]],
                    ["05", "Direct answer", PIPE_STEPS[4]],
                    ["06", "Stronger model", PIPE_STEPS[5]],
                    ["07", "Human review", PIPE_STEPS[6]],
                    ["08", "Logged", PIPE_STEPS[7]],
                  ].map(([num, title, desc]) => (
                    <div className="lp-pipe-m-item lp-reveal" key={num}>
                      <span className="lp-m-num">{num}</span>
                      <h4>{title}</h4>
                      <p>{desc}</p>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* ============ THREE SIGNALS ============ */}
        <section className="lp-signals" id="signals">
          <div className="lp-wrap">
            <span className="lp-eyebrow lp-reveal">Three signals</span>
            <h2 className="lp-h2 lp-reveal">Certainty is measured, not assumed.</h2>
            <p className="lp-lede lp-reveal" style={{ marginTop: 18 }}>
              Every answer is scored on three independent signals before it is allowed near a patient-facing screen.
            </p>

            <div className="lp-sig-cards" ref={sigRef} style={{ marginTop: 44 }}>
              <article
                className="lp-sig-card lp-reveal"
                tabIndex={0}
                onMouseEnter={triggerSignals}
                onFocus={triggerSignals}
              >
                <h3>Model probability</h3>
                <p className="lp-sc-desc">
                  Calibrated likelihood across candidate options or retrieved answers. A hesitant answer spreads probability thinly.
                </p>
                <div className="lp-sc-demo">
                  <div className="lp-bars">
                    {[
                      ["A", 0.22, 0],
                      ["B", 0.18, 60],
                      ["C", 0.86, 120],
                      ["D", 0.27, 180],
                    ].map(([k, w, delay]) => (
                      <div className="lp-bar-row" key={String(k)}>
                        <span className="lp-bar-key">{k}</span>
                        <div className="lp-bar-track">
                          <div
                            className="lp-bar-fill"
                            style={{
                              transform: barsActive ? `scaleX(${w})` : "scaleX(0)",
                              transition: reduced
                                ? "none"
                                : `transform 360ms cubic-bezier(.2,.7,.2,1) ${delay}ms`,
                            }}
                          />
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              </article>

              <article
                className="lp-sig-card lp-reveal"
                tabIndex={0}
                onMouseEnter={triggerSignals}
                onFocus={triggerSignals}
              >
                <h3>Answer consistency</h3>
                <p className="lp-sc-desc">
                  Agreement across independent TF-IDF and BM25 retrieval checks. Answers that agree across views are far more reliable.
                </p>
                <div className="lp-sc-demo">
                  <div className="lp-dots-row">
                    {[true, true, true, true, false].map((on, i) => (
                      <span
                        key={i}
                        className={`lp-d${on ? " on" : ""}`}
                        style={{
                          opacity: dotsActive ? 1 : 0,
                          transform: dotsActive ? "scale(1)" : "scale(.4)",
                          transition: reduced
                            ? "none"
                            : `opacity 240ms cubic-bezier(.2,.7,.2,1) ${i * 90}ms, transform 240ms cubic-bezier(.2,.7,.2,1) ${i * 90}ms`,
                        }}
                      />
                    ))}
                    <span
                      className="lp-dots-label"
                      style={{
                        opacity: dotsActive ? 1 : 0,
                        transition: reduced ? "none" : "opacity 240ms cubic-bezier(.2,.7,.2,1) 540ms",
                      }}
                    >
                      4 of 5 agree
                    </span>
                  </div>
                </div>
              </article>

              <article
                className="lp-sig-card lp-reveal"
                tabIndex={0}
                onMouseEnter={triggerSignals}
                onFocus={triggerSignals}
              >
                <h3>Evidence support</h3>
                <p className="lp-sc-desc">
                  Measured relevance and overlap between the answer and retrieved MedlinePlus and medical reference documents.
                </p>
                <div className="lp-sc-demo">
                  <div className="lp-slider-demo">
                    <div className="lp-sd-track">
                      <div
                        className="lp-sd-fill"
                        style={{ transform: `scaleX(${sdProgress.toFixed(4)})` }}
                      />
                      <div
                        className="lp-sd-thumb"
                        style={{ left: `${(sdProgress * 100).toFixed(1)}%` }}
                      />
                    </div>
                    <p className="lp-sd-label">{sdNum} percent evidence support</p>
                  </div>
                </div>
              </article>
            </div>

            <p className="lp-signals-note lp-reveal">
              Each signal can be fooled alone. Together they are far harder to fool.
            </p>
          </div>
        </section>

        {/* ============ TRY THE GAUGE ============ */}
        <section className="lp-play" id="gauge">
          <div className="lp-wrap">
            <span className="lp-eyebrow lp-reveal">Try the gauge</span>
            <h2 className="lp-h2 lp-reveal">Move the score. Watch the route change.</h2>

            <div className="lp-play-grid lp-reveal" style={{ marginTop: 44 }}>
              <div className="lp-play-gauge">
                <LandingGaugeSvg score={playScore} noNeedleTransition={isDraggingGauge} />
              </div>

              <div>
                <label className="lp-field-label" htmlFor="lp-scoreRange">
                  Drag to change the confidence score
                </label>
                <input
                  type="range"
                  id="lp-scoreRange"
                  min={0}
                  max={100}
                  step={1}
                  value={playVal}
                  aria-valuetext={`${playScore.toFixed(2)}, ${playZone} zone${riskChecked ? ", held for a human reviewer" : ""}`}
                  onPointerDown={() => setIsDraggingGauge(true)}
                  onPointerUp={() => setIsDraggingGauge(false)}
                  onChange={(e) => setPlayVal(Number(e.target.value))}
                />
                <div className="lp-play-tags">
                  {riskChecked && (
                    <span className="lp-tag-risk">
                      <span className="lp-dot" />
                      High-risk topic rule applied
                    </span>
                  )}
                </div>

                <div className="lp-result-panel" aria-live="polite">
                  <div className="lp-rp-state">
                    <span className={`lp-chip lp-chip-${playZone}`}>
                      <span className="lp-dot" />
                      <span>{playState.chip}</span>
                    </span>
                  </div>
                  <p className="lp-rp-title">{playState.title}</p>
                  <p className="lp-rp-body">{playState.body}</p>
                </div>

                <label className="lp-check-row" htmlFor="lp-riskCheck">
                  <input
                    type="checkbox"
                    id="lp-riskCheck"
                    checked={riskChecked}
                    onChange={(e) => setRiskChecked(e.target.checked)}
                  />
                  <span>This is a high-risk topic (for example a medicine dose)</span>
                </label>
              </div>
            </div>
          </div>
        </section>

        {/* ============ COMPARE ============ */}
        <section className="lp-compare" id="compare">
          <div className="lp-wrap">
            <span className="lp-eyebrow lp-reveal">Compare</span>
            <h2 className="lp-h2 lp-reveal">Plain chatbot versus ConfiRoute</h2>
            <p className="lp-lede lp-reveal" style={{ marginTop: 18 }}>
              Drag the handle to see what the same question looks like on both sides.
            </p>

            <div
              className="lp-split lp-reveal"
              ref={splitRef}
              style={{ marginTop: 36 }}
              onPointerDown={(e) => {
                splitDragRef.current = true;
                splitFromPointer(e.clientX);
                if (splitRef.current?.setPointerCapture) {
                  try {
                    splitRef.current.setPointerCapture(e.pointerId);
                  } catch {
                    /* ignore */
                  }
                }
              }}
              onPointerMove={(e) => {
                if (splitDragRef.current) {
                  e.preventDefault();
                  splitFromPointer(e.clientX);
                }
              }}
              onPointerUp={() => {
                splitDragRef.current = false;
              }}
              onPointerCancel={() => {
                splitDragRef.current = false;
              }}
            >
              <div
                className="lp-split-layer lp-split-left"
                style={{ clipPath: `inset(0 ${(100 - splitP).toFixed(2)}% 0 0)` }}
              >
                <p className="lp-sl-title">Plain chatbot</p>
                <p className="lp-sl-body">
                  Shows every answer the same way. No confidence score, no risk rule, no human in the loop.
                </p>
                <ul className="lp-sl-list">
                  <li>Every answer reads as equally certain</li>
                  <li>Nothing marks the dangerous ones</li>
                  <li>Nobody checks the draft</li>
                </ul>
              </div>
              <div
                className="lp-split-layer lp-split-right"
                style={{ clipPath: `inset(0 0 0 ${splitP.toFixed(2)}%)` }}
              >
                <LandingGaugeSvg score={0.22} />
                <div>
                  <p className="lp-sr-title">ConfiRoute</p>
                  <p className="lp-sr-body">
                    Shows the score, applies the high-risk rule and holds this answer for a person.
                  </p>
                  <span className="lp-chip lp-chip-red" style={{ marginTop: 14 }}>
                    <span className="lp-dot" />
                    Held for a human reviewer
                  </span>
                </div>
              </div>
              <div
                className="lp-split-handle"
                role="slider"
                tabIndex={0}
                aria-label="Comparison handle"
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={Math.round(splitP)}
                aria-valuetext={`${Math.round(splitP)} percent shown for the plain chatbot`}
                style={{
                  transform: `translateX(${((splitWidth * splitP) / 100).toFixed(1)}px)`,
                }}
                onKeyDown={(e) => {
                  const step = e.shiftKey ? 10 : 2;
                  if (e.key === "ArrowLeft") {
                    setSplitP((v) => clamp(v - step, 0, 100));
                    e.preventDefault();
                  } else if (e.key === "ArrowRight") {
                    setSplitP((v) => clamp(v + step, 0, 100));
                    e.preventDefault();
                  } else if (e.key === "Home") {
                    setSplitP(0);
                    e.preventDefault();
                  } else if (e.key === "End") {
                    setSplitP(100);
                    e.preventDefault();
                  }
                }}
              >
                <div className="lp-split-knob">
                  <svg viewBox="0 0 20 20" aria-hidden="true">
                    <path d="M7 4 L2 10 L7 16 Z M13 4 L18 10 L13 16 Z" />
                  </svg>
                </div>
              </div>
            </div>

            <div className="lp-split-legend">
              <span className="lp-chip">
                <span className="lp-dot" style={{ background: "var(--muted)" }} />
                Left: plain chatbot
              </span>
              <span className="lp-chip">
                <span className="lp-dot" style={{ background: "var(--teal)" }} />
                Right: ConfiRoute
              </span>
              <span className="lp-chip">Illustration</span>
            </div>
          </div>
        </section>

        {/* ============ HUMAN REVIEW + DASHBOARD ============ */}
        <section className="lp-review" id="review">
          <div className="lp-wrap">
            <span className="lp-eyebrow lp-reveal">Human review</span>
            <h2 className="lp-h2 lp-reveal">When the score is low, a person decides.</h2>
            <p className="lp-lede lp-reveal" style={{ marginTop: 18 }}>
              Held answers wait in a queue. A reviewer approves the draft, saves a correction or rejects it. The decision is written to the log.
            </p>

            <div className="lp-review-grid lp-reveal" ref={reviewGridRef} style={{ marginTop: 44 }}>
              <div className="lp-queue-card">
                <div className="lp-qc-head">
                  <span className="lp-qc-title">Reviewer queue</span>
                  <span className="lp-chip lp-chip-red">
                    <span className="lp-dot" />1 held case
                  </span>
                </div>
                <div className={`lp-qc-body${previewApproved ? " collapsed" : ""}`}>
                  <p className="lp-qc-q">
                    “What is the maximum daily dose of paracetamol for an adult?”
                  </p>
                  <div className="lp-qc-meta">
                    <span className="lp-chip lp-chip-red">
                      <span className="lp-dot" />
                      High-risk topic
                    </span>
                    <span className="lp-chip lp-chip-green">
                      <span className="lp-dot" />
                      Score 0.96
                    </span>
                    <span className="lp-chip">Demonstration data</span>
                  </div>
                  <div className="lp-qc-actions">
                    <button
                      type="button"
                      className="lp-btn lp-btn-primary"
                      onClick={triggerPreviewApprove}
                    >
                      Approve draft
                    </button>
                    <button type="button" className="lp-btn lp-btn-ghost" onClick={triggerPreviewApprove}>
                      Save correction
                    </button>
                    <button type="button" className="lp-btn lp-btn-ghost" onClick={triggerPreviewApprove}>
                      Reject answer
                    </button>
                  </div>
                </div>
                <div className="lp-toast-slot">
                  <div className={`lp-toast${previewApproved ? " in" : ""}`}>
                    Saved. The user will see your decision.
                  </div>
                </div>
              </div>

              <div className="lp-dash-card">
                <div className="lp-dash-head">
                  <span className="lp-qc-title">Dashboard preview</span>
                  <span className="lp-chip">Simulated preview data</span>
                </div>

                <div
                  className="lp-triage-bar"
                  role="img"
                  aria-label="Triage bar illustration: direct answers, re-checked, and held for review."
                >
                  <div
                    className="lp-tri lp-tri-g"
                    style={{
                      width: "54%",
                      transform: previewAnimated ? "scaleX(1)" : "scaleX(0)",
                      transition: reduced ? "none" : "transform 600ms cubic-bezier(.2,.7,.2,1) 0ms",
                    }}
                  />
                  <div
                    className="lp-tri lp-tri-a"
                    style={{
                      width: "26%",
                      transform: previewAnimated ? "scaleX(1)" : "scaleX(0)",
                      transition: reduced ? "none" : "transform 600ms cubic-bezier(.2,.7,.2,1) 120ms",
                    }}
                  />
                  <div
                    className="lp-tri lp-tri-r"
                    style={{
                      width: "16%",
                      transform: previewAnimated ? "scaleX(1)" : "scaleX(0)",
                      transition: reduced ? "none" : "transform 600ms cubic-bezier(.2,.7,.2,1) 240ms",
                    }}
                  />
                </div>
                <div className="lp-tri-legend">
                  <span>
                    <i style={{ background: "var(--green)" }} />
                    Answered directly
                  </span>
                  <span>
                    <i style={{ background: "var(--amber)" }} />
                    Re-checked
                  </span>
                  <span>
                    <i style={{ background: "var(--red)" }} />
                    Held for review
                  </span>
                </div>

                <div className="lp-chart">
                  <svg
                    viewBox="0 0 320 130"
                    width="100%"
                    height="auto"
                    role="img"
                    aria-label="Line chart illustration of routed questions over eight sessions."
                  >
                    <path className="axis" d="M0 110 H320" />
                    <path className="axis" d="M0 60 H320" opacity=".55" />
                    <path className="axis" d="M0 12 H320" opacity=".55" />
                    <path
                      className="line"
                      d="M6 96 L50 82 L94 88 L138 58 L182 62 L226 34 L270 40 L314 18"
                    />
                  </svg>
                </div>

                <div className="lp-dash-foot">
                  <p className="lp-small">
                    Live database metrics and held-out benchmark evaluations are available inside the app Dashboard.
                  </p>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* ============ PROJECT FACTS ============ */}
        <section className="lp-facts" id="facts">
          <div className="lp-wrap">
            <span className="lp-eyebrow lp-reveal">Project facts</span>
            <h2 className="lp-h2 lp-reveal">Built small, on purpose.</h2>

            <div className="lp-facts-grid lp-reveal" style={{ marginTop: 44 }}>
              <div className="lp-fact-block">
                <h3>Built with</h3>
                <div className="lp-chips">
                  <span className="lp-chip">Python</span>
                  <span className="lp-chip">FastAPI</span>
                  <span className="lp-chip">SQLite</span>
                  <span className="lp-chip">React</span>
                  <span className="lp-chip">Scikit-learn</span>
                  <span className="lp-chip">MedMCQA, MedQA, PubMedQA &amp; MedlinePlus</span>
                </div>
                <h3 style={{ marginTop: 34 }}>Zero-cost by design</h3>
                <p className="lp-small" style={{ fontSize: 15, color: "var(--muted)" }}>
                  Runs locally on a CPU laptop with trained Tier 1 (TF-IDF + Logistic Regression) and Tier 2 (BM25 + Gradient Boosting) models, plus an optional external AI adapter.
                </p>
              </div>
              <div className="lp-fact-block">
                <h3>Four evaluation setups</h3>
                <ol className="lp-setup-list">
                  <li>Tier 1 baseline</li>
                  <li>Tier 1 + confidence gating</li>
                  <li>Tier 1 + Tier 2 verification</li>
                  <li>Full ConfiRoute routing with human review</li>
                </ol>
              </div>
            </div>
          </div>
        </section>
      </main>

      {/* ============ TEAM + FOOTER ============ */}
      <footer className="lp-team" id="team">
        <div className="lp-wrap">
          <span className="lp-eyebrow">Team</span>
          <h2 className="lp-h2">Four people, one safety layer.</h2>
          <div className="lp-team-names">
            <div className="lp-team-name">
              <b>Ajay Gowda H</b>
              <span>CSE (AIML)</span>
            </div>
            <div className="lp-team-name">
              <b>Akash Mushgeri</b>
              <span>CSE (AIML)</span>
            </div>
            <div className="lp-team-name">
              <b>Chandana H</b>
              <span>CSE (AIML)</span>
            </div>
            <div className="lp-team-name">
              <b>Goutham Gowda A S</b>
              <span>CSE (AIML)</span>
            </div>
          </div>
          <p className="lp-team-inst">
            Global Academy of Technology, Department of CSE (AIML)
          </p>
          <div className="lp-team-cta">
            <a className="lp-btn lp-btn-onink" href="/app" onClick={handleOpenAppClick}>
              {openAppLabel}
            </a>
            <span className="lp-team-note">
              Research prototype on exam-style questions. Not medical advice.
            </span>
          </div>
          <div className="lp-foot">
            <span>ConfiRoute — confidence-aware medical QA routing</span>
            <span>Mini project, 2026</span>
          </div>
        </div>
      </footer>
    </div>
  );
}
