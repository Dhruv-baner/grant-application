"use client";
import { useState, type ReactNode } from "react";
import { eur, pct, splitLabel } from "@/lib/format";
import { locate, segments } from "@/lib/highlight";
import type { EvidenceItem } from "@/lib/evidence";
import type { CostSection, CriticPoint, Draft, DraftSection } from "@/lib/types";
import { RatingBadge, Warning } from "./ui";
import { UsefulMarks } from "./UsefulMarks";

const STATUS_WORD = { covered: "covered", weak: "hinted at", missing: "missing" } as const;
const PLACEHOLDER = /\[Consultant to confirm: ([^\]]+)\]/g;

type Point = CriticPoint & { i: number };
interface Marks { votes: Record<string, boolean>; onVote: (key: string, useful: boolean | null) => void }

/** Plain text with open placeholders marked, for places that do not need the highlighter. */
export function Rich({ text }: { text: string }) {
  return <>{segments(text, []).map((s, i) => (s.kind === "placeholder" ? <span key={i} className="font-medium text-caution underline decoration-dotted underline-offset-4">{s.text}</span> : <span key={i}>{s.text}</span>))}</>;
}

function Note({ children }: { children: ReactNode }) {
  return <div className="space-y-1">{children}</div>;
}

function ReviewerNote({ p, marks }: { p: Point; marks?: Marks }) {
  return (
    <Note>
      <p><strong className="font-semibold text-caution">{p.severity === "major" ? "Reviewer, serious" : "Reviewer"}</strong> {p.comment}</p>
      {marks && <UsefulMarks markKey={`reviewer_point:${p.i}`} votes={marks.votes} onVote={marks.onVote} />}
    </Note>
  );
}

/** One paragraph or bullet, with the notes that belong to it in the margin beside it. */
function Passage({ label, text, bullet, evidence, points, marks }: {
  label?: string | null; text: string; bullet?: boolean; evidence: EvidenceItem[]; points: Point[]; marks?: Marks;
}) {
  const used = evidence.filter((e) => locate(text, e.text));
  const mine = points.filter((p) => locate(text, p.quote));
  const open = [...text.matchAll(PLACEHOLDER)].map((m) => m[1]);
  const criteria = [...new Map(used.map((e) => [e.criterion, e])).values()];
  const parts = segments(text, used.map((e) => e.text));
  return (
    <div className="grid gap-2 lg:grid-cols-[minmax(0,1fr)_220px] lg:gap-10">
      <div>
        {label && <p className="font-sans text-xs font-medium text-muted">{label}</p>}
        <p className="whitespace-pre-line font-serif text-base">
          {bullet && <span aria-hidden className="mr-2">&bull;</span>}
          {parts.map((s, i) => s.kind === "evidence" ? <mark key={i}>{s.text}</mark>
            : s.kind === "placeholder" ? <span key={i} className="font-medium text-caution underline decoration-dotted underline-offset-4">{s.text}</span>
            : <span key={i}>{s.text}</span>)}
        </p>
      </div>
      <div className="space-y-2 font-sans text-xs text-muted">
        {criteria.map((e) => <p key={e.criterion}><strong className="font-semibold text-ink">Evidence</strong> for {e.criterion.toLowerCase()}, {STATUS_WORD[e.status]}.</p>)}
        {open.map((o, i) => <p key={i}><strong className="font-semibold text-caution">To confirm</strong> {o}</p>)}
        {mine.map((p) => <ReviewerNote key={p.i} p={p} marks={marks} />)}
      </div>
    </div>
  );
}

function unitsOf(s: DraftSection): { label: string | null; text: string; bullet: boolean }[] {
  const paragraphs = s.text.split(/\n{2,}/).filter(Boolean).map((p) => { const [label, rest] = splitLabel(p); return { label: label ? label.replace(/:$/, "") : null, text: rest, bullet: false }; });
  return [...paragraphs, ...s.bullets.map((b) => ({ label: null, text: b, bullet: true }))];
}

interface EditorProps {
  section: DraftSection;
  saving: boolean;
  error: string | null;
  onSave: (patch: { text: string; bullets?: string[] }) => void;
  onCancel: () => void;
}

function SectionEditor({ section, saving, error, onSave, onCancel }: EditorProps) {
  const [text, setText] = useState(section.text);
  const [bullets, setBullets] = useState(section.bullets.join("\n"));
  const hasBullets = section.id === "activities";
  return (
    <div className="space-y-4 text-sm">
      <div>
        <label className="label" htmlFor={`edit-${section.id}`}>Text</label>
        <textarea id={`edit-${section.id}`} className="input mt-2 text-base" rows={Math.min(14, Math.max(5, Math.ceil(text.length / 80) + 2))} value={text} onChange={(e) => setText(e.target.value)} maxLength={8000} />
      </div>
      {hasBullets && (
        <div>
          <label className="label" htmlFor={`edit-${section.id}-bullets`}>Activities, one per line</label>
          <textarea id={`edit-${section.id}-bullets`} className="input mt-2 text-base" rows={Math.min(12, section.bullets.length + 3)} value={bullets} onChange={(e) => setBullets(e.target.value)} />
        </div>
      )}
      {error && <p className="err" role="alert">{error}</p>}
      <div className="flex gap-4">
        <button className="btn" disabled={saving} onClick={() => onSave({ text, bullets: hasBullets ? bullets.split("\n") : undefined })}>{saving ? "Saving…" : "Save as new version"}</button>
        <button className="btn-quiet" disabled={saving} onClick={onCancel}>Cancel</button>
      </div>
    </div>
  );
}

function CostTable({ costs }: { costs: CostSection }) {
  const th = "py-2 pr-4 text-right text-xs font-normal text-muted last:pr-0";
  const td = "num py-2 pr-4 text-right last:pr-0";
  return (
    <div className="mt-6 overflow-x-auto text-sm">
      <table className="w-full min-w-[640px]">
        <caption className="sr-only">Eligible costs and credit by year</caption>
        <thead>
          <tr className="border-b border-ink">
            <th scope="col" className="py-2 pr-4 text-left text-xs font-normal text-muted">Year</th>
            <th scope="col" className={th}>Personnel</th>
            <th scope="col" className={th}>Contractors</th>
            <th scope="col" className={th}>Counted at 70%</th>
            <th scope="col" className={th}>Depreciation</th>
            <th scope="col" className={th}>Eligible</th>
            <th scope="col" className={th}>Credit at {pct(costs.rate)}</th>
          </tr>
        </thead>
        <tbody>
          {costs.lines.map((l) => (
            <tr key={l.year} className="border-b border-line">
              <th scope="row" className="num py-2 pr-4 text-left font-medium">{l.year}{l.cap_applied && <span className="ml-2 text-xs font-normal text-caution">capped</span>}</th>
              <td className={td}>{eur(l.personnel)}</td>
              <td className={td}>{eur(l.contractors)}</td>
              <td className={td}>{eur(l.contractors_eligible)}</td>
              <td className={td}>{eur(l.depreciation)}</td>
              <td className={td}>{eur(l.eligible)}</td>
              <td className={`${td} font-semibold`}>{eur(l.credit)}</td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr className="border-t border-ink">
            <th scope="row" colSpan={5} className="py-2 pr-4 text-left font-semibold">Total</th>
            <td className="num py-2 pr-4 text-right font-semibold">{eur(costs.total_eligible)}</td>
            <td className="num py-2 text-right font-semibold">{eur(costs.total_credit)}</td>
          </tr>
        </tfoot>
      </table>
    </div>
  );
}


function Notes({ back }: { back?: string }) {
  if (!back) return null;
  return (
    <details className="mt-6 font-sans text-sm text-muted">
      <summary className="cursor-pointer font-medium text-ink">English back-translation, to check the German</summary>
      <p className="mt-2 whitespace-pre-line">{back}</p>
    </details>
  );
}

function SectionShell({ heading, rating, reason, edited, tag, onEdit, loose, marks, children }: {
  heading: string; rating: DraftSection["rating"]; edited?: boolean; reason: string; tag?: string; onEdit?: () => void;
  loose?: Point[]; marks?: Marks; children: ReactNode;
}) {
  return (
    <section className="space-y-6 border-t border-line pt-10" aria-label={heading}>
      <div className="space-y-2">
        <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
          <h3 className="font-serif text-lg font-semibold">{heading}{edited && <span className="ml-2 font-sans text-xs font-normal text-muted">edited by consultant</span>}</h3>
          <div className="flex items-baseline gap-6 font-sans">
            <RatingBadge level={rating.level} />
            {onEdit && <button className="link" onClick={onEdit}>Edit</button>}
          </div>
        </div>
        <div className="grid gap-2 font-sans lg:grid-cols-[minmax(0,1fr)_220px] lg:gap-10">
          <div className="space-y-1">
            <p className="max-w-prose text-xs text-muted">{reason}</p>
            {tag && <p className="text-xs font-medium text-ink">{tag}</p>}
          </div>
          <div className="space-y-2 text-xs text-muted">{(loose ?? []).map((p) => <ReviewerNote key={p.i} p={p} marks={marks} />)}</div>
        </div>
      </div>
      <div>{children}</div>
    </section>
  );
}

interface Props {
  draft: Draft;
  critic?: CriticPoint[];
  evidence?: EvidenceItem[];
  votes?: Record<string, boolean>;
  onVote?: (key: string, useful: boolean | null) => void;
  editable: boolean;
  onSaveTitle: (title: string) => Promise<void>;
  onSaveSection: (id: string, patch: { text: string; bullets?: string[] }) => Promise<void>;
}

export function ReviewDocument({ draft, critic = [], evidence = [], votes, onVote, editable, onSaveTitle, onSaveSection }: Props) {
  const [editing, setEditing] = useState<string | null>(null);
  const [title, setTitle] = useState(draft.title);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const marks: Marks | undefined = votes && onVote ? { votes, onVote } : undefined;
  const points: Point[] = critic.map((p, i) => ({ ...p, i }));

  async function run(fn: () => Promise<void>) {
    setSaving(true); setError(null);
    try { await fn(); setEditing(null); } catch (e) { setError((e as Error).message); } finally { setSaving(false); }
  }

  return (
    <article aria-label="Draft application" lang={draft.language} className="space-y-10">
      {draft.language === "de" && (
        <Warning label="Machine translation">This German version was made by AI. Have a German speaker check it before it is sent. The English back-translation under each section helps you check it.</Warning>
      )}
      <header className="space-y-2">
        <p className="text-xs text-muted">{draft.language === "de" ? "BSFZ-Antrag, erster Entwurf" : "BSFZ application, first draft"}</p>
        {editing === "title" ? (
          <div className="space-y-4 text-sm">
            <label htmlFor="edit-title" className="sr-only">Project title</label>
            <input id="edit-title" className="input text-lg" value={title} maxLength={200} onChange={(e) => setTitle(e.target.value)} />
            {error && <p className="err" role="alert">{error}</p>}
            <div className="flex gap-4">
              <button className="btn" disabled={saving || !title.trim()} onClick={() => run(() => onSaveTitle(title.trim()))}>{saving ? "Saving…" : "Save as new version"}</button>
              <button className="btn-quiet" disabled={saving} onClick={() => { setEditing(null); setTitle(draft.title); setError(null); }}>Cancel</button>
            </div>
          </div>
        ) : (
          <div className="flex items-start justify-between gap-6">
            <h2 className="font-serif text-xl font-semibold"><Rich text={draft.title} /></h2>
            {editable && <button className="link shrink-0" onClick={() => { setTitle(draft.title); setEditing("title"); }}>Edit</button>}
          </div>
        )}
      </header>

      {draft.sections.map((s) => {
        const units = unitsOf(s);
        const loose = points.filter((p) => p.section === s.id && !units.some((u) => locate(u.text, p.quote)));
        const sectionPoints = points.filter((p) => p.section === s.id);
        return (
          <SectionShell key={s.id} heading={s.heading} rating={s.rating} reason={s.rating.reason} edited={s.edited} loose={loose} marks={marks}
            tag={s.id === "uncertainty" ? "This is the part the BSFZ judges." : undefined}
            onEdit={editable && editing !== s.id ? () => { setError(null); setEditing(s.id); } : undefined}>
            {editing === s.id ? (
              <SectionEditor section={s} saving={saving} error={error} onCancel={() => { setEditing(null); setError(null); }}
                onSave={(patch) => run(() => onSaveSection(s.id, patch))} />
            ) : (
              <>
                <div className="space-y-6">
                  {units.map((u, i) => <Passage key={i} label={u.label} text={u.text} bullet={u.bullet} evidence={evidence} points={sectionPoints} marks={marks} />)}
                </div>
                <Notes back={draft.back_translation?.[s.id]} />
              </>
            )}
          </SectionShell>
        );
      })}

      <SectionShell heading={draft.costs.heading} rating={draft.costs.rating} reason={draft.costs.rating.reason}>
        <div className="space-y-4 font-serif text-base">
          {draft.costs.text.split(/\n{2,}/).filter(Boolean).map((p, i) => <p key={i}>{p}</p>)}
        </div>
        <CostTable costs={draft.costs} />
        <p className="mt-4 font-sans text-xs text-muted">Figures come from the cost engine and cannot be edited here. To change them, edit the intake.</p>
      </SectionShell>
    </article>
  );
}
