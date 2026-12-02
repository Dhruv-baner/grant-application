"use client";
import { useState } from "react";
import { api, ApiError } from "@/lib/api";
import { when } from "@/lib/format";
import { useLoad } from "@/lib/hooks";
import type { Decision, ResearchFinding, ResearchRun } from "@/lib/types";
import { useHealth } from "./Health";

export const TAG_LABEL: Record<string, string> = {
  GERMANY: "Germany", NETHERLANDS: "Netherlands", EMPLOYEES: "Employees", GROUP: "Linked companies", RD: "R&D signs", NONE: "Nothing found", OTHER: "Other",
};

export function Finding({ f, onDecide, disabled }: { f: ResearchFinding; onDecide: (d: Decision) => void; disabled: boolean }) {
  return (
    <li className="space-y-2 border-b border-line py-4">
      <div className="flex flex-wrap items-baseline justify-between gap-4">
        <p className="text-sm"><span className="font-medium">{TAG_LABEL[f.tag]}{f.value ? `, about ${f.value}` : ""}.</span> {f.claim}</p>
        {f.tag !== "NONE" && (
          <div className="flex items-baseline gap-4 text-sm">
            <button className={`link ${f.decision === "accepted" ? "font-semibold" : ""}`} disabled={disabled} aria-pressed={f.decision === "accepted"} onClick={() => onDecide(f.decision === "accepted" ? "undecided" : "accepted")}>Accept</button>
            <button className={`link ${f.decision === "rejected" ? "font-semibold" : ""}`} disabled={disabled} aria-pressed={f.decision === "rejected"} onClick={() => onDecide(f.decision === "rejected" ? "undecided" : "rejected")}>Reject</button>
          </div>
        )}
      </div>
      {f.decision !== "undecided" && <p className="text-xs text-muted">You {f.decision} this.</p>}
      {f.sources.map((s, i) => (
        <blockquote key={i} className="space-y-1 pl-4 text-sm">
          {s.cited_text && <p>"{s.cited_text}"</p>}
          <p className="text-xs"><a className="text-accent underline underline-offset-4" href={s.url} target="_blank" rel="noreferrer">{s.title || s.url}</a></p>
        </blockquote>
      ))}
    </li>
  );
}

export function ResearchView({ run, onDecide, busy }: { run: ResearchRun; onDecide: (i: number, d: Decision) => void; busy: boolean }) {
  return (
    <div className="space-y-4">
      {run.cached && <p className="text-sm"><strong className="font-semibold text-caution">Saved example</strong> This is a replay of the saved run "{run.saved_as}". It was not made for this company.</p>}
      <p className="text-xs text-muted">{when(run.created_at)}, {run.cached ? "replayed" : `model ${run.model}`}, {run.searches} search{run.searches === 1 ? "" : "es"}{run.dropped > 0 ? `, ${run.dropped} claim${run.dropped === 1 ? "" : "s"} dropped because no source backed them` : ""}.</p>
      {run.errors.map((e, i) => <p key={i} className="text-sm"><strong className="font-semibold text-caution">Note</strong> {e}</p>)}
      {run.flags.map((f, i) => <p key={i} className="text-sm"><strong className={`font-semibold ${f.severity === "check" ? "text-caution" : "text-muted"}`}>{f.severity === "check" ? "Check" : "Note"}</strong> {f.message}</p>)}
      {run.findings.length > 0 && <ul className="border-t border-line">{run.findings.map((f) => <Finding key={f.index} f={f} disabled={busy} onDecide={(d) => onDecide(f.index, d)} />)}</ul>}
      {run.queries.length > 0 && (
        <details className="text-sm"><summary className="cursor-pointer text-muted">What was searched ({run.queries.length})</summary>
          <ul className="mt-2 list-disc space-y-1 pl-6 text-muted">{run.queries.map((q, i) => <li key={i}>{q}</li>)}</ul></details>
      )}
    </div>
  );
}

export function ResearchPanel({ enquiryId, onChanged }: { enquiryId: number; onChanged: () => void }) {
  const { health } = useHealth();
  const run = useLoad((s) => api.research(enquiryId, s), [enquiryId]);
  const examples = useLoad((s) => api.researchExamples(s), []);
  const [website, setWebsite] = useState("");
  const [example, setExample] = useState("");
  const [saveName, setSaveName] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const on = !!health?.ai_enabled;

  async function act(fn: () => Promise<unknown>, done?: string) {
    setBusy(true); setError(null); setMessage(null);
    try { await fn(); if (done) setMessage(done); run.reload(); examples.reload(); onChanged(); } catch (e) { if (e instanceof ApiError) setError(e); else throw e; } finally { setBusy(false); }
  }

  return (
    <section className="space-y-4 border-t border-line pt-6" aria-label="Company research">
      <h2 className="text-lg font-semibold">Company research</h2>
      <p className="max-w-prose text-sm text-muted">The AI searches the web for the company, up to 5 searches. Every finding links to the page it came from, and anything without a source is thrown away. These are suggestions: nothing changes until you accept a finding, and no figure is ever changed by research.</p>

      {!on && <p className="text-sm text-muted">Disabled. No API key is set. Add <code>ANTHROPIC_API_KEY</code> to <code>.env</code> and restart the backend. You can still replay a saved example below.</p>}
      <div className="flex flex-wrap items-end gap-4">
        <div className="min-w-[260px] flex-1">
          <label htmlFor="website" className="label">Company website <span className="font-normal text-muted">(optional)</span></label>
          <input id="website" className="input mt-2" placeholder="https://" value={website} onChange={(e) => setWebsite(e.target.value)} />
        </div>
        <button className="btn" disabled={!on || busy} onClick={() => act(() => api.runResearch(enquiryId, website.trim() || null))}>{busy ? "Working…" : run.data ? "Research again" : "Research this company"}</button>
      </div>
      {busy && <p className="text-sm text-muted" role="status">Searching the web. This can take up to a minute.</p>}
      {error && (
        <div className="space-y-1 text-sm" role="alert"><p><strong className="font-semibold text-bad">{error.message}</strong></p><p className="text-xs text-muted">Nothing was saved.</p></div>
      )}
      {message && <p className="text-sm" role="status">{message}</p>}

      {run.data && <ResearchView run={run.data} busy={busy} onDecide={(i, d) => act(() => api.decideFinding(enquiryId, run.data!.id, i, d))} />}
      {run.data === null && !run.loading && <p className="text-sm text-muted">No research has been run for this enquiry yet.</p>}

      <details className="text-sm">
        <summary className="cursor-pointer text-muted">Saved examples, for a demo that must not depend on the internet</summary>
        <div className="mt-4 space-y-4">
          <div className="flex flex-wrap items-end gap-4">
            <div><label htmlFor="example" className="label">Replay a saved run</label>
              <select id="example" className="input mt-2 max-w-xs" value={example} onChange={(e) => setExample(e.target.value)} disabled={!examples.data?.length}>
                <option value="">{examples.data?.length ? "Choose one" : "None saved yet"}</option>{examples.data?.map((n) => <option key={n} value={n}>{n}</option>)}
              </select></div>
            <button className="btn-quiet" disabled={!example || busy} onClick={() => act(() => api.replayExample(enquiryId, example))}>Replay</button>
          </div>
          <div className="flex flex-wrap items-end gap-4">
            <div><label htmlFor="save" className="label">Save the latest live run as an example</label>
              <input id="save" className="input mt-2 max-w-xs" placeholder="for example demo-company" value={saveName} onChange={(e) => setSaveName(e.target.value.toLowerCase())} /></div>
            <button className="btn-quiet" disabled={!saveName || !run.data || run.data.cached || busy} onClick={() => act(() => api.saveExample(enquiryId, saveName), `Saved as "${saveName}".`)}>Save</button>
          </div>
          <p className="hint">Only save a run you made on a real company. A replay is always labelled as one.</p>
        </div>
      </details>
    </section>
  );
}
