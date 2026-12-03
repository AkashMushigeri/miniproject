export type Band = "green" | "yellow" | "red";
export type Route = "direct" | "tier2" | "human";
export type Status = "answered" | "pending" | "resolved";

export interface Case {
  id: number;
  ts: string;
  question: string;
  options: { A: string; B: string; C: string; D: string } | null;
  subject: string;
  tier1_answer: string;
  signals: { s1: number; s2: number; s3: number };
  score: number;
  risk_flag: boolean;
  risk_reason: string | null;
  route: Route;
  band: Band;
  status: Status;
  tier_used: 1 | 2;
  tier2_answer: string | null;
  tier2_score: number | null;
  final_answer: string | null;
  reason: string;
  calls: number;
  cost_equiv: number | null;
  review: {
    decision: "approve" | "edit" | "reject";
    edited_answer: string | null;
    note: string;
    reviewer: string;
    ts: string;
  } | null;
}

export interface AskInput {
  question: string;
  options: { A: string; B: string; C: string; D: string } | null;
  subject: string;
}

export interface RoutingAdapter {
  ask(question: string, options: AskInput["options"], subject: string): Promise<Case>;
  askSync(question: string, options: AskInput["options"], subject: string): Case;
  getCase(id: number): Case | undefined;
  listCases(): Case[];
  queue(): Case[];
  review(
    id: number,
    decision: "approve" | "edit" | "reject",
    editedAnswer: string | null,
    note: string,
    reviewer: string
  ): Case | undefined;
  seed(n: number): Case[];
  reset(): void;
  subscribe(fn: () => void): () => void;
}
