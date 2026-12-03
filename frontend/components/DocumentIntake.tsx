"use client";
import { useRef, useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { FormState } from "@/lib/form";
import { applySuggestion, currentValue, isKnownField } from "@/lib/suggest";
import type { SuggestResult, Suggestion } from "@/lib/types";
import { SAMPLE_ENQUIRY_TEXT } from "@/lib/samples";
import { useHealth } from "./Health";

const MAX_BYTES = 4_000_000;
const short = (s: string, n = 140) => (s.length > n ? `${s.slice(0, n).trimEnd()}…` : s);

export function SuggestionRow({ s, form, done, onAccept, onSkip }: {
  s: Suggestion; form: FormState; done?: "accepted" | "skipped"; onAccept: () => void; onSkip: () => void;
}) {
  const now = currentValue(form, s).trim();
  const same = now === s.value || now.includes(s.value);
  return (
    <li className="space-y-2 border-b border-line py-4">
      <div className="flex flex-wrap items-baseline justify-between gap-4">
        <p className="text-sm"><span className="font-medium">{s.label}</span> <span className="num">{short(s.value, 200)}</span></p>
        {done ? <p className="text-xs text-muted">{done === "accepted" ? "Added to the form." : "Skipped."}</p> : (
          <div className="flex items-baseline gap-4 text-sm">
            <button className="link" onClick={onAccept} disabled={same}>{same ? "Already there" : now ? "Add to the form" : "Use this"}</button>
            <button className="link" onClick={onSkip}>Skip</button>
          </div>
        )}
      </div>
      {now && !same && !done && <p className="text-xs text-muted">The form has: {short(now)}. {["company_name", "project_title", "employees", "annual_revenue", "project_start_year", "team_headcount", "time_share_percent", "registered_in_germany"].includes(s.field) || /^year\./.test(s.field) ? "This would replace it." : "This would be added after it."}</p>}
      <blockquote className="pl-4 text-sm text-muted">"{short(s.quote, 260)}"</blockquote>
    </li>
  );
}

/** Paste an email or upload a file. The AI suggests values for the form, each with the words it came from, and you accept or skip each one. */
export function DocumentIntake({ form, onApply, demo = process.env.NEXT_PUBLIC_DEMO === "true" }: { form: FormState; onApply: (s: Suggestion) => void; demo?: boolean }) {
  const { health } = useHealth();
  const on = !!health?.ai_enabled;
  const [text, setText] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<SuggestResult | null>(null);
  const [done, setDone] = useState<Record<string, "accepted" | "skipped">>({});
  const picker = useRef<HTMLInputElement>(null);

  async function read() {
    setError(null); setResult(null); setDone({});
    if (file && file.size > MAX_BYTES) { setError(`That file is larger than ${MAX_BYTES / 1_000_000} MB. Paste the relevant text instead.`); return; }
    setBusy(true);
    try { setResult(file ? await api.suggestFromFile(file) : await api.suggestFromText(text)); }
    catch (e) { setError(e instanceof ApiError ? [e.message, ...e.parsed.messages.slice(1, 3)].join(" ") : "Could not read that."); }
    finally { setBusy(false); }
  }
  const list = (result?.suggestions ?? []).filter((s) => isKnownField(s.field));
  const open = list.filter((s) => !done[s.field] && currentValue(form, s).trim() !== s.value);

  return (
    <section aria-label="Start from a document" className="space-y-4 pb-10">
      <h2 className="font-serif text-lg font-semibold">Start from a document</h2>
      <p className="max-w-prose text-sm text-muted">Paste the client's email or notes, or upload a PDF, Word file or text file. The AI suggests what goes in the form and shows the exact words it took each from. Nothing is filled in until you accept it, and costs are only taken if the document states them.</p>
      {demo && <p className="text-sm"><strong className="font-semibold text-caution">Demo</strong> Paste made-up or sample text only. This site is public.</p>}
      {!on && <p className="text-sm text-muted">Disabled. No API key is set, so documents cannot be read. You can still fill in the form by hand.</p>}
      <div className="flex flex-wrap items-baseline justify-between gap-4">
        <label htmlFor="doc-text" className="label font-normal">Paste text</label>
        <button type="button" className="link text-sm" disabled={!on || busy || !!file} onClick={() => { setText(SAMPLE_ENQUIRY_TEXT); setError(null); }}>Use the sample enquiry</button>
      </div>
      <textarea id="doc-text" className="input" rows={5} value={text} disabled={!on || busy || !!file} maxLength={200000} onChange={(e) => setText(e.target.value)} />
      <div className="flex flex-wrap items-center gap-4">
        <input ref={picker} type="file" className="sr-only" aria-label="Upload a file" accept=".pdf,.docx,.txt,.md,.eml" disabled={!on || busy}
          onChange={(e) => { setFile(e.target.files?.[0] ?? null); setError(null); }} />
        <button type="button" className="btn-quiet" disabled={!on || busy} onClick={() => picker.current?.click()}>{file ? "Choose another file" : "Upload a file"}</button>
        {file && <span className="text-sm">{file.name} <button type="button" className="link" onClick={() => { setFile(null); if (picker.current) picker.current.value = ""; }}>Remove</button></span>}
        <button type="button" className="btn" disabled={!on || busy || (!file && text.trim().length < 10)} onClick={read}>{busy ? "Reading…" : "Read it"}</button>
        <span className="text-xs text-muted">Up to 4 MB. Scanned PDFs have no text to read.</span>
      </div>
      {busy && <p className="text-sm text-muted" role="status">Reading the document. This can take up to a minute.</p>}
      {error && <p className="err" role="alert">{error}</p>}
      {result && (
        <div className="space-y-4" aria-live="polite">
          <p className="text-sm">
            Read {result.kind}, {result.chars.toLocaleString("en-GB")} characters{result.truncated ? ", cut short because it was long" : ""}. Found <span className="num font-medium">{list.length}</span> thing{list.length === 1 ? "" : "s"} to suggest.
            {result.dropped > 0 && ` ${result.dropped} more ${result.dropped === 1 ? "was" : "were"} left out because the document does not back ${result.dropped === 1 ? "it" : "them"} up word for word.`}
          </p>
          {list.length === 0 && <p className="text-sm text-muted">Nothing in it matched the form. Try pasting the part that describes the project.</p>}
          {open.length > 1 && <button type="button" className="btn-quiet" onClick={() => { open.forEach(onApply); setDone((d) => ({ ...d, ...Object.fromEntries(open.map((s) => [s.field, "accepted" as const])) })); }}>Use all {open.length}</button>}
          <ul className="border-t border-line">
            {list.map((s) => <SuggestionRow key={s.field} s={s} form={form} done={done[s.field]}
              onAccept={() => { onApply(s); setDone((d) => ({ ...d, [s.field]: "accepted" })); }} onSkip={() => setDone((d) => ({ ...d, [s.field]: "skipped" }))} />)}
          </ul>
          <p className="text-xs text-muted">Check each figure against the document before you rely on it. The AI can still misread a number, even when its quote is right.</p>
        </div>
      )}
    </section>
  );
}
