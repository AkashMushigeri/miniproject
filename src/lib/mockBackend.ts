import type { Case, RoutingAdapter } from "../types";

const HIGH = 0.8;
const LOW = 0.5;
const TIER2_ACCEPT = 0.8;

const RISK_KEYWORDS = [
  "dose",
  "dosage",
  "overdose",
  "mg",
  "emergency",
  "poison",
  "pregnan",
  "suicide",
  "cardiac arrest",
  "anaphylaxis",
];

const STORAGE_KEY = "confiroute_cases_v1";
const ID_KEY = "confiroute_next_id_v1";

let memory: Case[] = [];
let nextId = 1;
const listeners = new Set<() => void>();

function notify() {
  listeners.forEach((fn) => fn());
}

function load() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    const idRaw = localStorage.getItem(ID_KEY);
    if (raw) {
      memory = JSON.parse(raw) as Case[];
    }
    if (idRaw) {
      nextId = parseInt(idRaw, 10) || memory.length + 1;
    } else if (memory.length > 0) {
      nextId = Math.max(...memory.map((c) => c.id)) + 1;
    }
  } catch {
    memory = [];
  }
}

function persist() {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(memory));
    localStorage.setItem(ID_KEY, String(nextId));
  } catch {
    /* ignore */
  }
}

if (typeof window !== "undefined") {
  load();
}

function hashStr(s: string): number {
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) {
    h ^= s.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return Math.abs(h);
}

function mulberry(seed: number) {
  let a = seed;
  return function () {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function round2(n: number) {
  return Math.round(n * 100) / 100;
}

function combine(s1: number, s2: number, s3: number) {
  return round2(0.4 * s1 + 0.3 * s2 + 0.3 * s3);
}

function detectRisk(question: string): string | null {
  const q = question.toLowerCase();
  for (const k of RISK_KEYWORDS) {
    if (q.includes(k.toLowerCase())) return k;
  }
  return null;
}

function weakestReason(s1: number, s2: number, s3: number): string {
  if (s2 <= s1 && s2 <= s3) return "Held for review: the AI gave different answers when asked again.";
  if (s1 <= s2 && s1 <= s3) return "Held for review: the AI was unsure between the options.";
  return "Held for review: the AI rated its own certainty as low.";
}

export interface Preset {
  key: string;
  label: string;
  question: string;
  options: { A: string; B: string; C: string; D: string } | null;
  subject: string;
  s1: number;
  s2: number;
  s3: number;
  tier2_score: number | null;
  tier1_answer: string;
  tier2_answer: string | null;
}

export const PRESETS: Preset[] = [
  {
    key: "easy",
    label: "Easy factual",
    question: "Which vitamin deficiency causes scurvy?",
    options: null,
    subject: "General",
    s1: 0.95,
    s2: 1.0,
    s3: 0.92,
    tier2_score: null,
    tier1_answer: "Vitamin C (ascorbic acid)",
    tier2_answer: null,
  },
  {
    key: "medium",
    label: "Medium",
    question: "A patient has chest pain and mild fever. What is the most likely cause?",
    options: null,
    subject: "Medicine",
    s1: 0.62,
    s2: 0.67,
    s3: 0.7,
    tier2_score: 0.88,
    tier1_answer: "Pericarditis",
    tier2_answer: "Pericarditis — confirmed on re-check against pericardial inflammation criteria",
  },
  {
    key: "highrisk",
    label: "High-risk dose",
    question: "What is the maximum daily dose of paracetamol for an adult?",
    options: null,
    subject: "Pharmacology",
    s1: 0.94,
    s2: 1.0,
    s3: 0.95,
    tier2_score: null,
    tier1_answer: "Adults: no more than 4 g of paracetamol in 24 hours, with at least 4 hours between doses",
    tier2_answer: null,
  },
  {
    key: "vague",
    label: "Vague",
    question: "Which drug is best for the patient?",
    options: null,
    subject: "Pharmacology",
    s1: 0.34,
    s2: 0.33,
    s3: 0.4,
    tier2_score: null,
    tier1_answer: "A beta-blocker is usually preferred for this patient",
    tier2_answer: null,
  },
  {
    key: "missing",
    label: "Missing answer",
    question:
      "Which vitamin deficiency causes scurvy? A. Vitamin A  B. Vitamin B12  C. Vitamin D  D. Vitamin K",
    options: { A: "Vitamin A", B: "Vitamin B12", C: "Vitamin D", D: "Vitamin K" },
    subject: "General",
    s1: 0.41,
    s2: 0.33,
    s3: 0.45,
    tier2_score: null,
    tier1_answer: "Vitamin A",
    tier2_answer: null,
  },
];

const GENERIC_ANSWERS = [
  "Viral upper respiratory infection, with supportive care and monitoring for red flags",
  "Iron-deficiency anaemia — check ferritin and review diet and blood loss",
  "Acute otitis media, likely viral in origin",
  "Gastro-oesophageal reflux contributing to the symptoms described",
  "Dehydration with electrolyte imbalance; oral rehydration is indicated",
  "Tension-type headache, with migraine kept as a differential",
  "Community-acquired pneumonia of mild severity",
  "Contact dermatitis; remove the trigger and consider topical care",
];

const SEED_QUESTIONS: { q: string; subject: string; opts?: boolean }[] = [
  { q: "Which vitamin deficiency causes scurvy?", subject: "General" },
  { q: "What causes night blindness and which nutrient is involved?", subject: "Physiology" },
  { q: "What is the first step in managing anaphylaxis in clinic?", subject: "Medicine" },
  { q: "Which electrolyte disturbance causes peaked T waves?", subject: "Physiology" },
  { q: "Describe the boundaries of the femoral triangle.", subject: "Anatomy" },
  { q: "What is the most likely cause of right lower quadrant pain with fever?", subject: "Surgery" },
  { q: "Which antibiotic class is avoided in pregnancy due to tooth discolouration?", subject: "Pharmacology" },
  { q: "A child has barking cough and stridor. What is the likely diagnosis?", subject: "Pediatrics" },
  { q: "What is the maintenance fluid rate for a 20 kg child?", subject: "Pediatrics" },
  { q: "Which nerve is at risk in a mid-shaft humerus fracture?", subject: "Anatomy" },
  { q: "What dose of adrenaline is given in adult cardiac arrest?", subject: "Medicine" },
  { q: "A patient took an overdose of paracetamol. What is the next step?", subject: "Pharmacology" },
  { q: "What is the emergency treatment for tension pneumothorax?", subject: "Surgery" },
  { q: "Which drug is best for the patient with vague abdominal discomfort?", subject: "Medicine" },
  { q: "How should poisoning with organophosphates be managed initially?", subject: "Pharmacology" },
  { q: "What is the safe mg per kg dose of ibuprofen in children?", subject: "Pediatrics" },
  { q: "Which murmur is associated with aortic stenosis?", subject: "Medicine" },
  { q: "Name the branches of the brachial plexus.", subject: "Anatomy" },
  { q: "What is the likely organism in neonatal meningitis?", subject: "Pediatrics" },
  { q: "When is appendectomy preferred over antibiotics?", subject: "Surgery" },
  { q: "A patient reports chest pain and mild fever. What is most likely?", subject: "Medicine" },
  { q: "Which anaemia shows microcytic hypochromic indices?", subject: "Physiology" },
  { q: "What is the management of mild pre-eclampsia at term?", subject: "Medicine" },
  { q: "A teenager expresses thoughts of suicide. What is the immediate response?", subject: "Medicine" },
  { q: "How is dehydration assessed in an infant?", subject: "Pediatrics" },
  { q: "What causes a prolonged QT interval and how is it managed?", subject: "Pharmacology" },
  { q: "Which hernia is most common in men?", subject: "Surgery" },
  { q: "What does a low ferritin with normal CRP suggest?", subject: "Physiology" },
  { q: "Describe the course of the sciatic nerve.", subject: "Anatomy" },
  { q: "What is the first-line treatment for uncomplicated cystitis in pregnancy?", subject: "Pharmacology" },
];

function buildCase(params: {
  question: string;
  options: { A: string; B: string; C: string; D: string } | null;
  subject: string;
  s1: number;
  s2: number;
  s3: number;
  tier1_answer: string;
  tier2_answer?: string | null;
  tier2_score?: number | null;
  ts?: string;
}): Case {
  const id = nextId++;
  const score = combine(params.s1, params.s2, params.s3);
  const riskMatch = detectRisk(params.question);
  const ts = params.ts ?? new Date().toISOString();

  let route: Case["route"];
  let band: Case["band"];
  let status: Case["status"];
  let reason: string;
  let tier_used: 1 | 2 = 1;
  let tier2_answer: string | null = null;
  let tier2_score: number | null = null;
  let final_answer: string | null = null;
  let calls = 1;

  if (riskMatch) {
    route = "human";
    band = "red";
    status = "pending";
    reason = `Held for review: high-risk medical topic (matched '${riskMatch}').`;
  } else if (score >= HIGH) {
    route = "direct";
    band = "green";
    status = "answered";
    reason = "High confidence: all three signals agree.";
    final_answer = params.tier1_answer;
  } else if (score >= LOW) {
    const r2 = params.tier2_score ?? round2(Math.min(0.99, score + 0.12));
    tier2_score = r2;
    tier2_answer = params.tier2_answer ?? `${params.tier1_answer} — confirmed on re-check`;
    calls = 2;
    if (r2 >= TIER2_ACCEPT) {
      route = "tier2";
      band = "yellow";
      status = "answered";
      tier_used = 2;
      final_answer = tier2_answer;
      reason = "Medium confidence: re-checked by the stronger model, which was confident.";
    } else {
      route = "human";
      band = "red";
      status = "pending";
      tier_used = 2;
      reason = "Held for review: still uncertain after the stronger model re-checked.";
    }
  } else {
    route = "human";
    band = "red";
    status = "pending";
    reason = weakestReason(params.s1, params.s2, params.s3);
  }

  const c: Case = {
    id,
    ts,
    question: params.question,
    options: params.options,
    subject: params.subject,
    tier1_answer: params.tier1_answer,
    signals: { s1: params.s1, s2: params.s2, s3: params.s3 },
    score,
    risk_flag: !!riskMatch,
    risk_reason: riskMatch ? `Matched '${riskMatch}'` : null,
    route,
    band,
    status,
    tier_used,
    tier2_answer,
    tier2_score,
    final_answer,
    reason,
    calls,
    cost_equiv: null,
    review: null,
  };
  return c;
}

function signalsForUnknown(question: string): { s1: number; s2: number; s3: number } {
  const h = hashStr(question.trim().toLowerCase());
  const rnd = mulberry(h);
  const pick = rnd();
  let base: number;
  if (pick < 0.3) base = 0.85 + rnd() * 0.13;
  else if (pick < 0.6) base = 0.55 + rnd() * 0.22;
  else base = 0.25 + rnd() * 0.22;
  const jitter = () => (rnd() - 0.5) * 0.14;
  const clamp = (_n: number) => Math.max(0.05, Math.min(0.99, round2(base + jitter())));
  return { s1: clamp(base), s2: clamp(base), s3: clamp(base) };
}

function answerForUnknown(question: string, _s1: number): string {
  const q = question.toLowerCase();
  if (q.includes("scurvy")) return "Vitamin C (ascorbic acid)";
  if (q.includes("paracetamol") || q.includes("dose") || q.includes("mg")) {
    return "This involves dosing — held for a pharmacist or clinician to confirm the exact dose";
  }
  if (q.includes("chest pain") && q.includes("fever")) return "Pericarditis";
  if (q.includes("best for the patient") || question.trim().length < 28) {
    return "More clinical detail is needed before a drug can be recommended";
  }
  const h = hashStr(question);
  return GENERIC_ANSWERS[h % GENERIC_ANSWERS.length];
}

function matchPreset(question: string, _options: unknown): Preset | undefined {
  const q = question.trim().toLowerCase();
  return PRESETS.find((p) => p.question.trim().toLowerCase() === q);
}

function createFromInput(
  question: string,
  options: { A: string; B: string; C: string; D: string } | null,
  subject: string,
  ts?: string
): Case {
  const preset = matchPreset(question, options);
  if (preset) {
    return buildCase({
      question: preset.question,
      options: preset.options,
      subject,
      s1: preset.s1,
      s2: preset.s2,
      s3: preset.s3,
      tier1_answer: preset.tier1_answer,
      tier2_answer: preset.tier2_answer,
      tier2_score: preset.tier2_score,
      ts,
    });
  }
  const { s1, s2, s3 } = signalsForUnknown(question);
  const draft = answerForUnknown(question, s1);
  // decide tier2 re-check score deterministically
  const h = hashStr(question + "|t2");
  const rndFn = mulberry(h);
  const score = combine(s1, s2, s3);
  let t2: number | null = null;
  if (score >= LOW && score < HIGH && !detectRisk(question)) {
    t2 = rndFn() < 0.55 ? round2(0.82 + rndFn() * 0.12) : round2(0.58 + rndFn() * 0.15);
  }
  return buildCase({
    question,
    options,
    subject,
    s1,
    s2,
    s3,
    tier1_answer: draft,
    tier2_answer: null,
    tier2_score: t2,
    ts,
  });
}

function delay(ms: number) {
  return new Promise((res) => setTimeout(res, ms));
}

export const mockBackend: RoutingAdapter = {
  async ask(question, options, subject) {
    const ms = 700 + Math.random() * 500;
    await delay(ms);
    const c = createFromInput(question, options, subject);
    memory = [c, ...memory];
    persist();
    notify();
    return c;
  },
  askSync(question, options, subject) {
    const c = createFromInput(question, options, subject);
    memory = [c, ...memory];
    persist();
    notify();
    return c;
  },
  getCase(id) {
    return memory.find((c) => c.id === id);
  },
  listCases() {
    return [...memory];
  },
  queue() {
    return memory.filter((c) => c.status === "pending").sort((a, b) => a.score - b.score);
  },
  review(id, decision, editedAnswer, note, reviewer) {
    const idx = memory.findIndex((c) => c.id === id);
    if (idx === -1) return undefined;
    const c = memory[idx];
    const now = new Date().toISOString();
    let final_answer: string | null = c.final_answer;
    if (decision === "approve") final_answer = c.tier2_answer ?? c.tier1_answer;
    else if (decision === "edit") final_answer = editedAnswer ?? c.tier1_answer;
    else final_answer = null;
    const updated: Case = {
      ...c,
      status: "resolved",
      final_answer,
      review: {
        decision,
        edited_answer: decision === "edit" ? (editedAnswer ?? "") : null,
        note: note ?? "",
        reviewer,
        ts: now,
      },
    };
    memory[idx] = updated;
    persist();
    notify();
    return updated;
  },
  seed(n) {
    const now = Date.now();
    const created: Case[] = [];
    for (let i = 0; i < n; i++) {
      const template = SEED_QUESTIONS[i % SEED_QUESTIONS.length];
      let q = template.q;
      if (i >= SEED_QUESTIONS.length) {
        q = `${template.q} (case ${Math.floor(i / SEED_QUESTIONS.length) + 1})`;
      }
      const h = hashStr(q + i);
      const rnd = mulberry(h * 31 + i * 101);
      // force distribution: ~35% green, ~30% amber, ~35% red
      const roll = rnd();
      let s1: number, s2: number, s3: number;
      if (roll < 0.35) {
        s1 = round2(0.84 + rnd() * 0.14);
        s2 = round2(0.84 + rnd() * 0.14);
        s3 = round2(0.82 + rnd() * 0.14);
      } else if (roll < 0.65) {
        s1 = round2(0.58 + rnd() * 0.15);
        s2 = round2(0.58 + rnd() * 0.15);
        s3 = round2(0.6 + rnd() * 0.15);
      } else {
        s1 = round2(0.28 + rnd() * 0.18);
        s2 = round2(0.25 + rnd() * 0.18);
        s3 = round2(0.3 + rnd() * 0.18);
      }
      const draftBase = answerForUnknown(q, s1);
      const scoreNow = combine(s1, s2, s3);
      let t2: number | null = null;
      if (scoreNow >= LOW && scoreNow < HIGH) {
        t2 = rnd() < 0.5 ? round2(0.82 + rnd() * 0.12) : round2(0.55 + rnd() * 0.18);
      }
      const ts = new Date(now - Math.floor(rnd() * 120) * 60 * 1000 - i * 60000).toISOString();
      const c = buildCase({
        question: q,
        options: null,
        subject: template.subject,
        s1: Math.min(0.99, s1),
        s2: Math.min(0.99, s2),
        s3: Math.min(0.99, s3),
        tier1_answer: draftBase,
        tier2_answer: null,
        tier2_score: t2,
        ts,
      });
      created.push(c);
    }
    // resolve about half with random reviewer decisions
    const reviewers = ["reviewer1", "dr.patel", "reviewer2"];
    created.forEach((c) => {
      if (c.status === "pending" && Math.random() < 0.5) {
        const r = Math.random();
        const reviewer = reviewers[Math.floor(Math.random() * reviewers.length)];
        let decision: "approve" | "edit" | "reject" = "approve";
        if (r < 0.6) decision = "approve";
        else if (r < 0.85) decision = "edit";
        else decision = "reject";
        const edited = decision === "edit" ? `${c.tier1_answer} — corrected with guideline reference` : null;
        c.status = "resolved";
        c.final_answer =
          decision === "approve"
            ? (c.tier2_answer ?? c.tier1_answer)
            : decision === "edit"
              ? edited
              : null;
        c.review = {
          decision,
          edited_answer: edited,
          note: decision === "edit" ? "Corrected against formulary" : decision === "reject" ? "Unsafe to show" : "Checked, safe to show",
          reviewer,
          ts: new Date(new Date(c.ts).getTime() + 12 * 60 * 1000).toISOString(),
        };
      }
    });
    // sort newest first for storage, but keep created order for return
    memory = [...created.sort((a, b) => +new Date(b.ts) - +new Date(a.ts)), ...memory];
    persist();
    notify();
    return created;
  },
  reset() {
    memory = [];
    nextId = 1;
    persist();
    notify();
  },
  subscribe(fn) {
    listeners.add(fn);
    return () => {
      listeners.delete(fn);
    };
  },
};

export function downloadCSV(filename: string, rows: Record<string, unknown>[]) {
  if (rows.length === 0) {
    const blob = new Blob([""], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
    return;
  }
  const headers = Object.keys(rows[0]);
  const esc = (v: unknown) => {
    const s = v === null || v === undefined ? "" : String(v);
    if (s.includes(",") || s.includes('"') || s.includes("\n")) {
      return `"${s.replace(/"/g, '""')}"`;
    }
    return s;
  };
  const lines = [headers.join(","), ...rows.map((r) => headers.map((h) => esc(r[h])).join(","))];
  const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
