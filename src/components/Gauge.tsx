import { useEffect, useRef, useState } from "react";

interface GaugeProps {
  score: number;
  size?: number;
}

function polar(cx: number, cy: number, r: number, deg: number) {
  const rad = (deg * Math.PI) / 180;
  return { x: cx + r * Math.cos(rad), y: cy - r * Math.sin(rad) };
}

function arcPath(cx: number, cy: number, r: number, startDeg: number, endDeg: number) {
  const s = polar(cx, cy, r, startDeg);
  const e = polar(cx, cy, r, endDeg);
  // moving from start (left, 180) to end (right, 0) clockwise over top
  return `M ${s.x.toFixed(2)} ${s.y.toFixed(2)} A ${r} ${r} 0 0 1 ${e.x.toFixed(2)} ${e.y.toFixed(2)}`;
}

function zoneFor(score: number): "green zone" | "amber zone" | "red zone" {
  if (score >= 0.8) return "green zone";
  if (score >= 0.5) return "amber zone";
  return "red zone";
}

function prefersReducedMotion() {
  if (typeof window === "undefined" || !window.matchMedia) return false;
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

export default function Gauge({ score, size = 200 }: GaugeProps) {
  const clamped = Math.max(0, Math.min(1, score));
  const [display, setDisplay] = useState(() => (prefersReducedMotion() ? clamped : 0));
  const rafRef = useRef<number | null>(null);

  useEffect(() => {
    if (prefersReducedMotion()) {
      setDisplay(clamped);
      return;
    }
    const start = performance.now();
    const dur = 600;
    const from = 0;
    const to = clamped;
    const tick = (t: number) => {
      const p = Math.min(1, (t - start) / dur);
      const eased = 1 - Math.pow(1 - p, 3);
      setDisplay(from + (to - from) * eased);
      if (p < 1) {
        rafRef.current = requestAnimationFrame(tick);
      }
    };
    rafRef.current = requestAnimationFrame(tick);
    return () => {
      if (rafRef.current) cancelAnimationFrame(rafRef.current);
    };
    // animate once when score identity changes — re-run on score change
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [score]);

  const cx = 100;
  const cy = 100;
  const r = 80;

  const activeZone = zoneFor(clamped);
  const redActive = activeZone === "red zone";
  const amberActive = activeZone === "amber zone";
  const greenActive = activeZone === "green zone";

  const angleFor = (s: number) => 180 - s * 180;
  const needleAngle = angleFor(display);
  const needleEnd = polar(cx, cy, r - 14, needleAngle);

  // threshold tick positions
  const tick50Outer = polar(cx, cy, r + 10, angleFor(0.5));
  const tick50Inner = polar(cx, cy, r + 4, angleFor(0.5));
  const tick80Outer = polar(cx, cy, r + 10, angleFor(0.8));
  const tick80Inner = polar(cx, cy, r + 4, angleFor(0.8));
  const label50 = polar(cx, cy, r + 22, angleFor(0.5));
  const label80 = polar(cx, cy, r + 22, angleFor(0.8));

  const zone = zoneFor(clamped);

  return (
    <div
      className="gauge-wrap flex flex-col items-center"
      style={{ width: `min(${size}px, 100%)`, maxWidth: "100%" }}
      role="img"
      aria-label={`Confidence score ${clamped.toFixed(2)}, ${zone}`}
    >
      <svg
        width={size}
        height={size * 0.66}
        viewBox="0 0 200 128"
        aria-hidden="true"
        focusable="false"
        style={{ maxWidth: "100%", height: "auto", overflow: "visible" }}
      >
        {/* three arcs with small gaps */}
        <path
          d={arcPath(cx, cy, r, 180, 92)}
          fill="none"
          stroke="#D6453D"
          strokeWidth={15}
          strokeLinecap="butt"
          opacity={redActive ? 1 : 0.28}
        />
        <path
          d={arcPath(cx, cy, r, 88, 38)}
          fill="none"
          stroke="#E0A100"
          strokeWidth={15}
          strokeLinecap="butt"
          opacity={amberActive ? 1 : 0.28}
        />
        <path
          d={arcPath(cx, cy, r, 34, 0)}
          fill="none"
          stroke="#1F9D6B"
          strokeWidth={15}
          strokeLinecap="butt"
          opacity={greenActive ? 1 : 0.28}
        />
        {/* tick marks */}
        <line
          x1={tick50Inner.x}
          y1={tick50Inner.y}
          x2={tick50Outer.x}
          y2={tick50Outer.y}
          stroke="#4B6577"
          strokeWidth={1.5}
        />
        <line
          x1={tick80Inner.x}
          y1={tick80Inner.y}
          x2={tick80Outer.x}
          y2={tick80Outer.y}
          stroke="#4B6577"
          strokeWidth={1.5}
        />
        <text
          x={Math.min(178, Math.max(22, label50.x))}
          y={label50.y + 4}
          textAnchor="middle"
          fontSize={11}
          fill="#4B6577"
          fontFamily="'Public Sans', system-ui, sans-serif"
        >
          0.50
        </text>
        <text
          x={Math.min(178, Math.max(22, label80.x))}
          y={label80.y + 4}
          textAnchor="middle"
          fontSize={11}
          fill="#4B6577"
          fontFamily="'Public Sans', system-ui, sans-serif"
        >
          0.80
        </text>
        {/* needle */}
        <line
          x1={cx}
          y1={cy}
          x2={needleEnd.x}
          y2={needleEnd.y}
          stroke="#0F2A3D"
          strokeWidth={3}
          strokeLinecap="round"
        />
        <circle cx={cx} cy={cy} r={7} fill="#0F2A3D" />
        <circle cx={cx} cy={cy} r={2.5} fill="#FFFFFF" />
      </svg>
      <div
        className="font-serif-display"
        style={{ fontSize: 26, lineHeight: 1, marginTop: -4, color: "var(--ink)", fontWeight: 500 }}
        aria-hidden="true"
      >
        {clamped.toFixed(2)}
      </div>
    </div>
  );
}
