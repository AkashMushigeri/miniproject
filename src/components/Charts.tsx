import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  ReferenceArea,
  LineChart,
  Line,
  ReferenceLine,
  Cell,
} from "recharts";
import type { Case } from "../types";

function useReducedMotion() {
  if (typeof window === "undefined" || !window.matchMedia) return false;
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

export function ScoreHistogram({ cases }: { cases: Case[] }) {
  const reduceMotion = useReducedMotion();
  const bins = Array.from({ length: 10 }, (_, i) => ({
    bin: `${(i / 10).toFixed(1)}–${((i + 1) / 10).toFixed(1)}`,
    start: i / 10,
    count: 0,
  }));
  cases.forEach((c) => {
    const idx = Math.min(9, Math.floor(c.score * 10));
    bins[idx].count += 1;
  });
  const summary = bins.map((b) => `${b.bin}: ${b.count}`).join(", ");

  return (
    <div className="h-[240px] w-full min-w-0">
      <div
        role="img"
        aria-label={`Histogram of confidence scores. ${cases.length} answers total. ${summary}. Red zone below 0.50, amber 0.50 to 0.80, green 0.80 and above.`}
        className="h-full w-full"
      >
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={bins} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
            <CartesianGrid stroke="#E1E9EE" vertical={false} />
            <XAxis dataKey="bin" tick={{ fontSize: 10 }} interval={2} tickLine={false} axisLine={{ stroke: "#D5E0E7" }} />
            <YAxis allowDecimals={false} tickLine={false} axisLine={false} width={36} />
            <Tooltip
              contentStyle={{ borderRadius: 10, border: "1px solid var(--line)", fontSize: 13 }}
              labelFormatter={(l) => `Scores ${l}`}
            />
            {/* threshold zones */}
            <ReferenceArea x1="0.0–0.1" x2="0.4–0.5" fill="#D6453D" fillOpacity={0.14} strokeOpacity={0} />
            <ReferenceArea x1="0.5–0.6" x2="0.7–0.8" fill="#E0A100" fillOpacity={0.14} strokeOpacity={0} />
            <ReferenceArea x1="0.8–0.9" x2="0.9–1.0" fill="#1F9D6B" fillOpacity={0.14} strokeOpacity={0} />
            <Bar dataKey="count" radius={[4, 4, 0, 0]} isAnimationActive={!reduceMotion}>
              {bins.map((_, i) => (
                <Cell key={i} fill="#0E7C86" />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
      {/* Screen-reader data table */}
      <table className="sr-only">
        <caption>Confidence score counts by bin</caption>
        <tbody>
          {bins.map((b) => (
            <tr key={b.bin}>
              <th scope="row">{b.bin}</th>
              <td>{b.count}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function EscalationLine({ cases, limitPct }: { cases: Case[]; limitPct: number }) {
  const reduceMotion = useReducedMotion();
  // sort oldest first, take rolling 10-question share sent to humans
  const sorted = [...cases].sort((a, b) => +new Date(a.ts) - +new Date(b.ts));
  const points: { n: number; pct: number }[] = [];
  for (let i = 0; i < sorted.length; i++) {
    const window = sorted.slice(Math.max(0, i - 9), i + 1);
    const esc = window.filter((c) => c.route === "human").length;
    points.push({ n: i + 1, pct: Math.round((esc / window.length) * 100) });
  }
  const data = points.slice(-40);

  if (data.length === 0) {
    return (
      <div
        className="flex h-[240px] items-center justify-center px-4 text-center text-[14px]"
        style={{ color: "var(--muted)" }}
        role="status"
      >
        No data yet. Ask a medical question to populate live charts.
      </div>
    );
  }

  const latest = data[data.length - 1]?.pct ?? 0;

  return (
    <div className="h-[240px] w-full min-w-0">
      <div
        role="img"
        aria-label={`Share sent to humans over time. ${data.length} points, latest ${latest} percent. Dashed limit line at ${limitPct} percent.`}
        className="h-full w-full"
      >
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
            <CartesianGrid stroke="#E1E9EE" vertical={false} />
            <XAxis dataKey="n" tickLine={false} axisLine={{ stroke: "#D5E0E7" }} tick={{ fontSize: 11 }} label={{ value: "Question number", fontSize: 11, fill: "#4B6577", position: "insideBottom", offset: -2 }} />
            <YAxis domain={[0, 100]} tickFormatter={(v) => `${v}%`} tickLine={false} axisLine={false} width={48} />
            <Tooltip
              contentStyle={{ borderRadius: 10, border: "1px solid var(--line)", fontSize: 13 }}
              formatter={(v) => [`${v}%`, "Sent to humans"]}
              labelFormatter={(l) => `Question ${l}`}
            />
            <ReferenceLine y={limitPct} stroke="#D6453D" strokeDasharray="6 4" strokeWidth={1.5} />
            <Line type="monotone" dataKey="pct" stroke="#0E7C86" strokeWidth={3} dot={false} isAnimationActive={!reduceMotion} />
          </LineChart>
        </ResponsiveContainer>
      </div>
      <table className="sr-only">
        <caption>Rolling share sent to humans</caption>
        <tbody>
          {data.map((d) => (
            <tr key={d.n}>
              <th scope="row">Question {d.n}</th>
              <td>{d.pct}%</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
