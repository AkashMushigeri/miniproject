export default function TriageBar({
  green,
  amber,
  red,
}: {
  green: number;
  amber: number;
  red: number;
}) {
  const total = green + amber + red;
  const pg = total ? (green / total) * 100 : 0;
  const pa = total ? (amber / total) * 100 : 0;
  const pr = total ? (red / total) * 100 : 0;
  return (
    <div className="min-w-0">
      <div
        className="flex w-full min-w-0 overflow-hidden"
        style={{ height: 42, borderRadius: 10, border: "1px solid var(--line)", background: "#EEF1F3" }}
        role="img"
        aria-label={`Answered directly ${green}, stronger model ${amber}, human reviewer ${red}`}
      >
        {total === 0 ? (
          <div
            className="flex w-full items-center justify-center px-2 text-[14px]"
            style={{ color: "var(--muted)" }}
          >
            No questions yet
          </div>
        ) : (
          <>
            {pg > 0 && (
              <div
                className="flex min-w-0 items-center justify-center overflow-hidden text-[14px] font-bold"
                style={{
                  flexGrow: pg,
                  flexShrink: 1,
                  flexBasis: 0,
                  minWidth: pg >= 8 ? 44 : 3,
                  background: "var(--green)",
                  color: "#fff",
                  boxShadow: "inset 0 0 0 100px rgba(0,0,0,0.14)",
                }}
                aria-hidden="true"
              >
                {pg >= 14 ? (
                  <span style={{ textShadow: "0 1px 2px rgba(0,0,0,0.5)" }}>{Math.round(pg)}%</span>
                ) : (
                  ""
                )}
              </div>
            )}
            {pa > 0 && (
              <div
                className="flex min-w-0 items-center justify-center overflow-hidden text-[14px] font-bold"
                style={{
                  flexGrow: pa,
                  flexShrink: 1,
                  flexBasis: 0,
                  minWidth: pa >= 8 ? 44 : 3,
                  background: "var(--amber)",
                  color: "var(--ink)",
                }}
                aria-hidden="true"
              >
                {pa >= 14 ? `${Math.round(pa)}%` : ""}
              </div>
            )}
            {pr > 0 && (
              <div
                className="flex min-w-0 items-center justify-center overflow-hidden text-[14px] font-bold"
                style={{
                  flexGrow: pr,
                  flexShrink: 1,
                  flexBasis: 0,
                  minWidth: pr >= 8 ? 44 : 3,
                  background: "var(--red)",
                  color: "#fff",
                  boxShadow: "inset 0 0 0 100px rgba(0,0,0,0.10)",
                }}
                aria-hidden="true"
              >
                {pr >= 14 ? (
                  <span style={{ textShadow: "0 1px 2px rgba(0,0,0,0.5)" }}>{Math.round(pr)}%</span>
                ) : (
                  ""
                )}
              </div>
            )}
          </>
        )}
      </div>
      <div className="mt-2 flex flex-wrap gap-x-5 gap-y-2 text-[14px]">
        <span className="inline-flex min-h-[24px] items-center gap-2">
          <span className="inline-block h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: "var(--green)" }} aria-hidden="true" />
          <span style={{ color: "var(--ink)" }}>Answered directly · {green}</span>
        </span>
        <span className="inline-flex min-h-[24px] items-center gap-2">
          <span className="inline-block h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: "var(--amber)" }} aria-hidden="true" />
          <span style={{ color: "var(--ink)" }}>Stronger model · {amber}</span>
        </span>
        <span className="inline-flex min-h-[24px] items-center gap-2">
          <span className="inline-block h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: "var(--red)" }} aria-hidden="true" />
          <span style={{ color: "var(--ink)" }}>Human reviewer · {red}</span>
        </span>
      </div>
    </div>
  );
}
