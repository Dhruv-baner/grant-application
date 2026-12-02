"use client";
import Link from "next/link";
import { useState } from "react";
import { exportUrl } from "@/lib/api";
import { auditLabel } from "@/lib/audit";
import { splitAround, VERDICT_LABEL, when } from "@/lib/format";
import type { AiReview, AuditEvent, Criterion, EligibilityResult, Evidence, Note, VersionInfo } from "@/lib/types";
import { CriterionLine } from "./LivePanel";
import { VerdictChip, Warning } from "./ui";
import { UsefulMarks } from "./UsefulMarks";

export function Block({ title, children, right }: { title: string; children: React.ReactNode; right?: React.ReactNode }) {
  return (
    <section className="space-y-4 border-t border-line pt-4">
      <div className="flex items-baseline justify-between gap-4"><h2 className="h-section">{title}</h2>{right}</div>
      <div className="space-y-4">{children}</div>
    </section>
  );
}

export function NotesChecklist({ notes, done, onToggle }: { notes: Note[]; done: string[]; onToggle: (text: string) => void }) {
  const warnings = notes.filter((n) => n.severity === "warning");
  const checks = notes.filter((n) => n.severity === "check");
  const info = notes.filter((n) => n.severity === "info");
  const ticked = checks.filter((n) => done.includes(n.text)).length;

  return (
    <Block title="Before you send" right={checks.length > 0 ? <span className="num text-xs text-muted">{ticked} of {checks.length} checked</span> : undefined}>
      {warnings.map((n, i) => <Warning key={i}>{n.text}</Warning>)}
      <ul className="space-y-2">
        {checks.map((n, i) => (
          <li key={i} className="text-sm">
            <label className="flex cursor-pointer items-start gap-2">
              <input type="checkbox" className="mt-1 h-4 w-4 shrink-0 accent-accent" checked={done.includes(n.text)} onChange={() => onToggle(n.text)} />
              <span className={done.includes(n.text) ? "text-muted line-through" : ""}>{n.text}</span>
            </label>
          </li>
        ))}
      </ul>
      {info.length > 0 && (
        <details className="text-sm">
          <summary className="cursor-pointer text-muted">Good to know ({info.length})</summary>
          <ul className="mt-2 list-disc space-y-2 pl-4 text-muted">{info.map((n, i) => <li key={i}>{n.text}</li>)}</ul>
        </details>
      )}
    </Block>
  );
}

export function ExportPanel({ enquiryId, version, latest, status, openPlaceholders, language = "en" }: {
  enquiryId: number; version: number; latest: number; status: string; openPlaceholders: number; language?: "en" | "de";
}) {
  const [notes, setNotes] = useState(false);
  const marked = notes || status === "drafted" || version !== latest;
  return (
    <Block title="Download">
      <div className="flex flex-wrap gap-4">
        <a className="btn-quiet" href={exportUrl(enquiryId, "docx", version, notes)} download>Word (.docx)</a>
        <a className="btn-quiet" href={exportUrl(enquiryId, "pdf", version, notes)} download>PDF</a>
      </div>
      <label className="flex cursor-pointer items-start gap-2 text-sm">
        <input type="checkbox" className="mt-1 h-4 w-4 shrink-0 accent-accent" checked={notes} onChange={(e) => setNotes(e.target.checked)} />
        <span>Include review notes<span className="block text-xs text-muted">Ratings, checks and evidence, for the consultant only.</span></span>
      </label>
      <ul className="space-y-1 text-xs text-muted">
        <li>Downloads version {version}{version !== latest ? ", an earlier draft" : ""}.</li>
        {notes
          ? <li className="font-medium text-bad">Review copy: marked as internal on every page. Do not send it to the client.</li>
          : marked && <li>Marked "{language === "de" ? "ENTWURF, maschinell übersetzt" : "DRAFT, not yet reviewed"}" on every page{version !== latest ? ", because it is not the latest version" : " until you mark the enquiry as reviewed"}.</li>}
        {language === "de" && <li>German file: numbers and labels use German formats.</li>}
        {openPlaceholders > 0 && <li className="font-medium text-caution">{openPlaceholders} placeholder{openPlaceholders === 1 ? " is" : "s are"} still open. They show highlighted in the file.</li>}
      </ul>
    </Block>
  );
}

function Quote({ e }: { e: Evidence }) {
  return (
    <blockquote className="space-y-1 pl-4 text-sm">
      <p>"{splitAround(e.sentence, e.phrase).map((s, i) => (s.hit ? <mark key={i}>{s.text}</mark> : <span key={i}>{s.text}</span>))}"</p>
      <p className="text-xs text-muted">in the field "{e.field}"</p>
    </blockquote>
  );
}

/** A sentence that matched two signals is only quoted once. */
export function uniqueBySentence(list: Evidence[]): Evidence[] {
  const seen = new Set<string>();
  return list.filter((e) => (seen.has(e.sentence) ? false : (seen.add(e.sentence), true)));
}

function CriterionDetail({ c }: { c: Criterion }) {
  return (
    <li className="space-y-2 border-b border-line py-2">
      <CriterionLine c={c} />
      {uniqueBySentence(c.evidence).slice(0, 2).map((e, i) => <Quote key={i} e={e} />)}
      {c.question && <p className="text-sm text-muted"><span className="font-medium text-ink">Ask the client:</span> {c.question}</p>}
    </li>
  );
}

export const BASIS_LABEL = {
  confirmed: "Confirmed by rules and AI",
  ai_override: "AI overrides the rules",
  rules_only: "Rules only, not yet checked by AI",
  gate: "Not registered in Germany",
} as const;
const BASIS_STYLE = { confirmed: "text-ink", ai_override: "text-caution", rules_only: "text-muted", gate: "text-bad" } as const;

export function EligibilityPanel({ elig, review, votes, onVote }: {
  elig: EligibilityResult; review?: AiReview | null; votes?: Record<string, boolean>; onVote?: (key: string, useful: boolean | null) => void;
}) {
  const shown = review ? review.final.final : elig;
  return (
    <Block title="R&D check" right={<VerdictChip verdict={shown.verdict} />}>
      {review && <p className={`text-sm font-medium ${BASIS_STYLE[review.final.basis]}`}>{BASIS_LABEL[review.final.basis]}</p>}
      {review && votes && onVote && <UsefulMarks markKey="verdict:final" votes={votes} onVote={onVote} question="Was this answer useful?" />}
      <p className="text-sm">{shown.headline}</p>
      {shown.gate.germany !== "pass" && <p className="text-sm font-medium text-caution">{shown.gate.message}</p>}
      {review && (
        <details className="text-sm">
          <summary className="cursor-pointer font-medium">How we got here</summary>
          <ul className="mt-2 list-disc space-y-2 pl-4 text-muted">
            <li>Rules said: {VERDICT_LABEL[review.final.rules_verdict]}.</li>
            <li>{review.final.ai_verdict ? `AI said: ${VERDICT_LABEL[review.final.ai_verdict]}.` : "AI: no usable answer."}</li>
            <li>{review.final.explanation}</li>
          </ul>
        </details>
      )}
      <details open>
        <summary className="cursor-pointer text-sm font-medium">Evidence by criterion</summary>
        <ul className="mt-2 border-t border-line">{shown.criteria.map((c) => <CriterionDetail key={c.id} c={c} />)}</ul>
      </details>
      {shown.routine_signals.length > 0 && (
        <div className="space-y-2">
          <p className="text-sm font-medium text-bad">Routine-work wording</p>
          {shown.routine_signals.slice(0, 4).map((e, i) => <Quote key={i} e={e} />)}
        </div>
      )}
      {shown.negated.length > 0 && (
        <p className="text-xs text-muted">Ignored because the sentence says "not" or "no": {shown.negated.map((e) => `"${e.phrase}"`).join(", ")}.</p>
      )}
      <p className="hint">{shown.source === "rules" ? "Rule-based triage. " : ""}{shown.caveat}</p>
    </Block>
  );
}

export function HistoryPanel({ enquiryId, versions, audit, viewing, latest, onSelect }: {
  enquiryId: number; versions: VersionInfo[]; audit: AuditEvent[]; viewing: number; latest: number; onSelect: (v: number | null) => void;
}) {
  const previous = versions.length > 1 ? versions[versions.length - 2].version : null;
  return (
    <Block title="History" right={previous ? <Link className="link" href={`/enquiries/${enquiryId}/compare/${previous}/${latest}`}>Compare versions</Link> : undefined}>
      <ul className="space-y-2">
        {[...versions].reverse().map((v) => (
          <li key={v.version}>
            <button onClick={() => onSelect(v.version === latest ? null : v.version)} aria-current={v.version === viewing ? "true" : undefined}
              className={`w-full text-left text-sm hover:underline ${v.version === viewing ? "font-semibold" : ""}`}>
              <span className="num">Version {v.version}</span>, {v.source === "consultant" ? "consultant edit" : v.source === "ai" ? (v.note ?? "AI draft") : "template"}
              <span className="block text-xs font-normal text-muted">{when(v.created_at)}{v.version === latest ? ", latest" : ""}</span>
            </button>
          </li>
        ))}
      </ul>
      <details className="text-sm">
        <summary className="cursor-pointer text-muted">Audit trail ({audit.length})</summary>
        <ol className="mt-2 space-y-2">
          {audit.map((a, i) => (
            <li key={i}><p>{auditLabel(a)}</p><p className="text-xs text-muted">{when(a.at)}, {a.actor}</p></li>
          ))}
        </ol>
      </details>
    </Block>
  );
}
