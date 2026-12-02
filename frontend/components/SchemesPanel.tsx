"use client";
import { SCHEME_VERDICT } from "@/lib/format";
import type { Comparison, SchemeMatch, SchemeMatches, SchemeSource } from "@/lib/types";

const VERDICT_STYLE: Record<string, string> = {
  likely_fit: "text-ink", possible: "text-caution", unlikely: "text-bad", needs_info: "text-muted", not_applicable: "text-muted",
};

export function MatchBlock({ m }: { m: SchemeMatch }) {
  return (
    <article className="space-y-4 border-t border-line pt-6" aria-label={m.name}>
      <div className="flex flex-wrap items-baseline justify-between gap-4">
        <h3 className="text-lg font-semibold">{m.name}</h3>
        <p className={`text-sm font-medium ${VERDICT_STYLE[m.verdict]}`}>{SCHEME_VERDICT[m.verdict]}</p>
      </div>
      <ul className="list-disc space-y-1 pl-6 text-sm">{m.reasons.map((r, i) => <li key={i}>{r}</li>)}</ul>
      {m.open_questions.length > 0 && (
        <div className="space-y-1 text-sm">
          <p className="font-medium">Questions to ask the client</p>
          <ul className="list-disc space-y-1 pl-6 text-muted">{m.open_questions.map((q, i) => <li key={i}>{q}</li>)}</ul>
        </div>
      )}
      <details className="text-sm">
        <summary className="cursor-pointer font-medium">Check before relying on this</summary>
        <ul className="mt-2 list-disc space-y-1 pl-6 text-muted">{m.to_verify.map((v, i) => <li key={i}>{v}</li>)}</ul>
        <p className="mt-2 text-xs text-muted">{m.status_note}</p>
      </details>
    </article>
  );
}

export function CompareTable({ comparison, sources }: { comparison: Comparison; sources: Record<string, SchemeSource[]> }) {
  const label = (scheme: string, id: string) => sources[scheme]?.find((s) => s.id === id);
  return (
    <div className="space-y-4 overflow-x-auto text-sm">
      <table className="w-full min-w-[640px] align-top">
        <caption className="sr-only">The two schemes side by side</caption>
        <thead>
          <tr className="border-b border-ink text-xs text-muted">
            <th scope="col" className="w-32 py-2 pr-4 text-left font-normal">&nbsp;</th>
            {comparison.schemes.map((s) => <th key={s.id} scope="col" className="py-2 pr-6 text-left font-medium text-ink">{s.name}</th>)}
          </tr>
        </thead>
        <tbody>
          {comparison.rows.map((r) => (
            <tr key={r.aspect} className="border-b border-line align-top">
              <th scope="row" className="py-2 pr-4 text-left font-medium">{r.aspect}</th>
              {r.cells.map((c) => {
                const src = label(c.scheme, c.source);
                return (
                  <td key={c.scheme} className="py-2 pr-6">
                    <p>{c.value}</p>
                    {src && <p className="text-xs text-muted">Source: {src.url ? <a className="text-accent underline underline-offset-4" href={src.url} target="_blank" rel="noreferrer">{src.title}</a> : src.title}, checked {src.checked}</p>}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function NetherlandsChoice({ value, from, onChange }: { value: boolean | null; from: SchemeMatches["netherlands_from"]; onChange: (v: boolean | null) => void }) {
  const current = value === null ? "unknown" : value ? "yes" : "no";
  return (
    <div className="space-y-1">
      <label htmlFor="nl" className="label">Does the company have a presence in the Netherlands?</label>
      <select id="nl" className="input max-w-xs" value={current} onChange={(e) => onChange(e.target.value === "unknown" ? null : e.target.value === "yes")}>
        <option value="unknown">Not known yet</option><option value="yes">Yes</option><option value="no">No</option>
      </select>
      <p className="hint">{from === "research" ? "Taken from a research finding you accepted. Change it here to override." : from === "consultant" ? "Your answer." : "The Dutch scheme only helps a company that pays Dutch payroll tax."}</p>
    </div>
  );
}
