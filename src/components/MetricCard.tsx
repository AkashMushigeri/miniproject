export default function MetricCard({ value, label }: { value: string; label: string }) {
  return (
    <div
      className="min-w-0 flex-1 bg-white p-4 sm:min-w-[150px]"
      style={{ border: "1px solid var(--line)", borderRadius: 14 }}
    >
      <div className="font-serif-display" style={{ fontSize: 32, lineHeight: 1.1, color: "var(--ink)", overflowWrap: "break-word" }}>
        {value}
      </div>
      <div className="mt-1 text-[14px]" style={{ color: "var(--muted)" }}>
        {label}
      </div>
    </div>
  );
}
