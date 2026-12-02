"use client";
import { useState, type ReactNode } from "react";
import { eur, pct, splitLabel, splitPlaceholders } from "@/lib/format";
import type { CostSection, CriticPoint, Draft, DraftSection } from "@/lib/types";
import { RatingBadge, Warning } from "./ui";

export function Rich({ text }: { text: string }) {
  return <>{splitPlaceholders(text).map((s, i) => (s.hit ? <mark key={i}>{s.text}</mark> : <span key={i}>{s.text}</span>))}</>;
}

function Paragraphs({ text }: { text: string }) {
  return (
    <div className="space-y-4">
      {text.split(/\n{2,}/).filter(Boolean).map((p, i) => {
        const [label, rest] = splitLabel(p);
        return (
          <div key={i}>
            {label && <p className="text-xs font-medium text-muted">{label.replace(/:$/, "")}</p>}
            <p className="whitespace-pre-line"><Rich text={rest} /></p>
          </div>
        );
      })}
    </div>
  );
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

function Notes({ points, back }: { points: CriticPoint[]; back?: string }) {
  if (!points.length && !back) return null;
  return (
    <div className="mt-6 space-y-4 text-sm">
      {points.map((p, i) => (
        <div key={i} className="space-y-1">
          <p><strong className="font-semibold text-caution">{p.severity === "major" ? "Reviewer, serious" : "Reviewer"}</strong> {p.comment}</p>
          <p className="pl-4 text-muted">"{p.quote}"</p>
        </div>
      ))}
      {back && (
        <details className="text-muted">
          <summary className="cursor-pointer font-medium text-ink">English back-translation, to check the German</summary>
          <p className="mt-2 whitespace-pre-line">{back}</p>
        </details>
      )}
    </div>
  );
}

function SectionShell({ heading, rating, reason, edited, tag, onEdit, children }: {
  heading: string; rating: DraftSection["rating"]; edited?: boolean; reason: string; tag?: string; onEdit?: () => void; children: ReactNode;
}) {
  return (
    <section className="space-y-4 border-t border-line pt-10" aria-label={heading}>
      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
        <h3 className="text-lg font-semibold">{heading}{edited && <span className="ml-2 text-xs font-normal text-muted">edited by consultant</span>}</h3>
        <div className="flex items-baseline gap-6">
          <RatingBadge level={rating.level} />
          {onEdit && <button className="link" onClick={onEdit}>Edit</button>}
        </div>
      </div>
      <p className="max-w-prose text-xs text-muted">{reason}</p>
      {tag && <p className="text-xs font-medium text-ink">{tag}</p>}
      <div className="text-base">{children}</div>
    </section>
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

interface Props {
  draft: Draft;
  critic?: CriticPoint[];
  editable: boolean;
  onSaveTitle: (title: string) => Promise<void>;
  onSaveSection: (id: string, patch: { text: string; bullets?: string[] }) => Promise<void>;
}

export function ReviewDocument({ draft, critic = [], editable, onSaveTitle, onSaveSection }: Props) {
  const [editing, setEditing] = useState<string | null>(null);
  const [title, setTitle] = useState(draft.title);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function run(fn: () => Promise<void>) {
    setSaving(true); setError(null);
    try { await fn(); setEditing(null); } catch (e) { setError((e as Error).message); } finally { setSaving(false); }
  }

  return (
    <article aria-label="Draft application" lang={draft.language} className="space-y-10 lg:pr-10">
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
            <h2 className="text-xl font-semibold"><Rich text={draft.title} /></h2>
            {editable && <button className="link shrink-0" onClick={() => { setTitle(draft.title); setEditing("title"); }}>Edit</button>}
          </div>
        )}
      </header>

      {draft.sections.map((s) => (
        <SectionShell key={s.id} heading={s.heading} rating={s.rating} reason={s.rating.reason} edited={s.edited}
          tag={s.id === "uncertainty" ? "This is the part the BSFZ judges." : undefined}
          onEdit={editable && editing !== s.id ? () => { setError(null); setEditing(s.id); } : undefined}>
          {editing === s.id ? (
            <SectionEditor section={s} saving={saving} error={error} onCancel={() => { setEditing(null); setError(null); }}
              onSave={(patch) => run(() => onSaveSection(s.id, patch))} />
          ) : (
            <>
              <Paragraphs text={s.text} />
              {s.bullets.length > 0 && (
                <ul className="mt-4 list-disc space-y-2 pl-6">
                  {s.bullets.map((b, i) => <li key={i}><Rich text={b} /></li>)}
                </ul>
              )}
              <Notes points={critic.filter((p) => p.section === s.id)} back={draft.back_translation?.[s.id]} />
            </>
          )}
        </SectionShell>
      ))}

      <SectionShell heading={draft.costs.heading} rating={draft.costs.rating} reason={draft.costs.rating.reason}>
        <Paragraphs text={draft.costs.text} />
        <CostTable costs={draft.costs} />
        <p className="mt-4 text-xs text-muted">Figures come from the cost engine and cannot be edited here. To change them, edit the intake.</p>
      </SectionShell>
    </article>
  );
}
