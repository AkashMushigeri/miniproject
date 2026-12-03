import { TriangleAlert } from "lucide-react";

export default function AlertBanner({ text }: { text: string }) {
  return (
    <div
      className="flex min-w-0 items-start gap-3 px-4 py-3"
      style={{
        border: "1px solid var(--line)",
        borderLeft: "4px solid var(--red)",
        background: "var(--red-tint)",
        borderRadius: 10,
      }}
      role="alert"
    >
      <TriangleAlert size={19} aria-hidden="true" focusable="false" style={{ color: "#A9322A", flexShrink: 0, marginTop: 2 }} />
      <p className="min-w-0 text-[15px]" style={{ color: "var(--ink)", overflowWrap: "break-word" }}>
        {text}
      </p>
    </div>
  );
}
