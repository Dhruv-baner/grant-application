/** Plain SVG bars. Colour always carries a meaning, and the numbers are written out next to every bar. */
export type Tone = "accent" | "ink" | "muted" | "bad" | "caution" | "line";
const FILL: Record<Tone, string> = { accent: "fill-accent", ink: "fill-ink", muted: "fill-muted", bad: "fill-bad", caution: "fill-caution", line: "fill-line" };

export interface Part { label: string; value: number; tone: Tone; text?: string }

/** One bar split into parts that add up to the whole. */
export function StackedBar({ parts, label }: { parts: Part[]; label: string }) {
  const total = parts.reduce((n, p) => n + Math.max(0, p.value), 0);
  let x = 0;
  return (
    <svg role="img" aria-label={label} viewBox="0 0 100 4" preserveAspectRatio="none" className="h-2 w-full">
      <rect x="0" y="0" width="100" height="4" className="fill-line" />
      {total > 0 && parts.map((p) => {
        const w = (Math.max(0, p.value) / total) * 100;
        const rect = <rect key={p.label} x={x} y="0" width={w} height="4" className={FILL[p.tone]} />;
        x += w;
        return rect;
      })}
    </svg>
  );
}

export interface Row { label: string; value: number; max: number; tone: Tone; text: string; note?: string }

/** One bar per row, each against the same maximum, with the figure written beside it. */
export function BarRows({ rows, caption }: { rows: Row[]; caption: string }) {
  return (
    <ul aria-label={caption} className="space-y-4">
      {rows.map((r) => (
        <li key={r.label} className="grid items-center gap-x-4 gap-y-1 sm:grid-cols-[minmax(0,200px)_minmax(0,1fr)_80px]">
          <span className="text-sm">{r.label}{r.note && <span className="block text-xs text-muted">{r.note}</span>}</span>
          <svg role="img" aria-label={`${r.label}: ${r.text}`} viewBox="0 0 100 4" preserveAspectRatio="none" className="h-2 w-full">
            <rect x="0" y="0" width="100" height="4" className="fill-line" />
            <rect x="0" y="0" width={r.max > 0 ? Math.min(100, (r.value / r.max) * 100) : 0} height="4" className={FILL[r.tone]} />
          </svg>
          <span className="num text-sm font-medium sm:text-right">{r.text}</span>
        </li>
      ))}
    </ul>
  );
}
