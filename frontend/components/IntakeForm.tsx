"use client";
import { useRef, useState, type ReactNode } from "react";
import { ApiError } from "@/lib/api";
import { toIntake, MAX_YEARS, emptyYear, type FormErrors, type FormState } from "@/lib/form";
import { SAMPLES } from "@/lib/samples";
import type { EligibilityResult, Intake } from "@/lib/types";
import { applySuggestion } from "@/lib/suggest";
import { DocumentIntake } from "./DocumentIntake";
import { LivePanel } from "./LivePanel";
import { ErrorBox, Warning } from "./ui";

interface Props {
  initial: FormState;
  currentYear: number;
  submitLabel: string;
  showSamples?: boolean;
  readDocuments?: boolean;
  onSubmit: (intake: Intake, confirm: boolean) => Promise<void>;
  onCancel?: () => void;
}

const fid = (name: string) => `f-${name.replace(/\./g, "-")}`;

function Section({ title, help, children }: { title: string; help: ReactNode; children: ReactNode }) {
  return (
    <fieldset className="grid gap-6 border-t border-line py-10 lg:grid-cols-[200px_minmax(0,1fr)]">
      <legend className="sr-only">{title}</legend>
      <div aria-hidden>
        <h2 className="h-section">{title}</h2>
        <p className="mt-2 text-sm text-muted">{help}</p>
      </div>
      <div className="space-y-6">{children}</div>
    </fieldset>
  );
}

function Field({ name, label, hint, error, optional, children }: {
  name: string; label: string; hint?: string; error?: string; optional?: boolean; children: ReactNode;
}) {
  return (
    <div>
      <label htmlFor={fid(name)} className="label">{label}{optional && <span className="font-normal text-muted"> (optional)</span>}</label>
      <div className="mt-2">{children}</div>
      {hint && !error && <p className="hint">{hint}</p>}
      {error && <p className="err" id={`${fid(name)}-err`}>{error}</p>}
    </div>
  );
}

export function IntakeForm({ initial, currentYear, submitLabel, showSamples, readDocuments, onSubmit, onCancel }: Props) {
  const [form, setForm] = useState<FormState>(initial);
  const [errors, setErrors] = useState<FormErrors>({});
  const [serverMessages, setServerMessages] = useState<string[]>([]);
  const [confirmation, setConfirmation] = useState<EligibilityResult | null>(null);
  const [pending, setPending] = useState(false);
  const top = useRef<HTMLDivElement>(null);

  const yearOptions = Array.from({ length: 5 }, (_, i) => currentYear - 4 + i);
  const set = <K extends keyof FormState>(key: K, value: FormState[K]) => {
    setForm((f) => ({ ...f, [key]: value }));
    setErrors((e) => { if (!e[key as string]) return e; const { [key as string]: _drop, ...rest } = e; return rest; });
    setConfirmation(null);
  };
  const setYear = (i: number, key: keyof FormState["years"][number], value: string) => {
    setForm((f) => ({ ...f, years: f.years.map((y, j) => (j === i ? { ...y, [key]: value } : y)) }));
    setErrors((e) => { const k = `years.${i}.${key}`; if (!e[k]) return e; const { [k]: _drop, ...rest } = e; return rest; });
    setConfirmation(null);
  };
  const cls = (name: string) => `input ${errors[name] ? "input-error" : ""}`;
  const aria = (name: string) => ({ id: fid(name), "aria-invalid": errors[name] ? true : undefined, "aria-describedby": errors[name] ? `${fid(name)}-err` : undefined });

  async function submit(confirm: boolean) {
    setServerMessages([]);
    const result = toIntake(form, currentYear);
    if (!result.ok) {
      setErrors(result.errors);
      const first = Object.keys(result.errors)[0];
      requestAnimationFrame(() => document.getElementById(fid(first))?.focus());
      return;
    }
    setErrors({});
    setPending(true);
    try {
      await onSubmit(result.intake, confirm);
    } catch (e) {
      if (e instanceof ApiError && e.code === "confirmation_required" && e.parsed.eligibility) {
        setConfirmation(e.parsed.eligibility);
      } else if (e instanceof ApiError) {
        setServerMessages(e.parsed.messages);
        top.current?.scrollIntoView({ behavior: "smooth", block: "start" });
      } else {
        setServerMessages(["Something went wrong. Try again."]);
      }
    } finally {
      setPending(false);
    }
  }

  const errorCount = Object.keys(errors).length;

  return (
    <form noValidate onSubmit={(e) => { e.preventDefault(); void submit(false); }} className="grid gap-10 lg:grid-cols-[minmax(0,1fr)_340px] lg:divide-x lg:divide-line">
      <div ref={top}>
        {showSamples && (
          <div className="mb-4 flex flex-wrap items-center gap-4 text-sm">
            <span className="text-muted">Try it with:</span>
            {SAMPLES.map((s) => (
              <button key={s.id} type="button" className="btn-quiet" onClick={() => { setForm(s.form(currentYear)); setErrors({}); setConfirmation(null); setServerMessages([]); }}>
                {s.label}
              </button>
            ))}
          </div>
        )}

        {(errorCount > 0 || serverMessages.length > 0) && (
          <div className="my-6">
            <ErrorBox title={errorCount > 0 ? `Fix ${errorCount} thing${errorCount === 1 ? "" : "s"} before continuing` : "The server could not accept this"}>
              {errorCount > 0
                ? <p>The fields are marked below.</p>
                : <ul className="list-disc pl-4">{serverMessages.map((m, i) => <li key={i}>{m}</li>)}</ul>}
            </ErrorBox>
          </div>
        )}

        {readDocuments && <DocumentIntake form={form} onApply={(sug) => { setForm((f) => applySuggestion(f, sug)); setConfirmation(null); }} />}

        <Section title="Company" help="Who the client is. Employees and revenue decide the credit rate: 35% for an SME, 25% otherwise.">
          <Field name="company_name" label="Company name" error={errors.company_name}>
            <input {...aria("company_name")} className={cls("company_name")} value={form.company_name} maxLength={200} onChange={(e) => set("company_name", e.target.value)} />
          </Field>
          <Field name="company_description" label="What the company does" optional>
            <textarea {...aria("company_description")} className={cls("company_description")} rows={2} maxLength={2000} value={form.company_description} onChange={(e) => set("company_description", e.target.value)} />
          </Field>
          <div className="grid gap-6 sm:grid-cols-2">
            <Field name="employees" label="Employees" error={errors.employees}>
              <input {...aria("employees")} className={cls("employees")} inputMode="numeric" value={form.employees} onChange={(e) => set("employees", e.target.value)} />
            </Field>
            <Field name="annual_revenue" label="Annual revenue (EUR)" error={errors.annual_revenue}>
              <input {...aria("annual_revenue")} className={cls("annual_revenue")} inputMode="decimal" value={form.annual_revenue} onChange={(e) => set("annual_revenue", e.target.value)} />
            </Field>
          </div>
          <Field name="registered_in_germany" label="Registered in Germany?" hint="The Forschungszulage is a German tax credit, so this must be yes.">
            <select {...aria("registered_in_germany")} className="input" value={form.registered_in_germany} onChange={(e) => set("registered_in_germany", e.target.value as FormState["registered_in_germany"])}>
              <option value="unknown">Not sure yet</option><option value="yes">Yes</option><option value="no">No</option>
            </select>
          </Field>
        </Section>

        <Section title="The project" help="In the client's own words. The BSFZ looks for new knowledge, real technical uncertainty and a systematic approach. Be specific.">
          <Field name="project_title" label="Project title" optional hint="Leave blank and the draft shows a placeholder.">
            <input {...aria("project_title")} className={cls("project_title")} value={form.project_title} maxLength={200} onChange={(e) => set("project_title", e.target.value)} />
          </Field>
          <Field name="problem" label="What problem are they solving?" error={errors.problem}>
            <textarea {...aria("problem")} className={cls("problem")} rows={3} value={form.problem} onChange={(e) => set("problem", e.target.value)} />
          </Field>
          <Field name="uncertainty" label="What is technically uncertain?" error={errors.uncertainty} hint="What do they not know yet, and why can existing methods not solve it?">
            <textarea {...aria("uncertainty")} className={cls("uncertainty")} rows={4} value={form.uncertainty} onChange={(e) => set("uncertainty", e.target.value)} />
          </Field>
          <Field name="novelty" label="What is new?" error={errors.novelty} hint="New compared with what already exists, not just new to the company.">
            <textarea {...aria("novelty")} className={cls("novelty")} rows={3} value={form.novelty} onChange={(e) => set("novelty", e.target.value)} />
          </Field>
          <Field name="approach" label="How are they working on it?" error={errors.approach} hint="Experiments, tests, work packages, who does what.">
            <textarea {...aria("approach")} className={cls("approach")} rows={3} value={form.approach} onChange={(e) => set("approach", e.target.value)} />
          </Field>
        </Section>

        <Section title="Team" help="Who works on the project and how much of their time it takes.">
          <div className="grid gap-6 sm:grid-cols-3">
            <Field name="project_start_year" label="Started in" optional error={errors.project_start_year}>
              <input {...aria("project_start_year")} className={cls("project_start_year")} inputMode="numeric" placeholder="e.g. 2025" value={form.project_start_year} onChange={(e) => set("project_start_year", e.target.value)} />
            </Field>
            <Field name="team_headcount" label="People" optional error={errors.team_headcount}>
              <input {...aria("team_headcount")} className={cls("team_headcount")} inputMode="numeric" value={form.team_headcount} onChange={(e) => set("team_headcount", e.target.value)} />
            </Field>
            <Field name="time_share_percent" label="Share of their time (%)" optional error={errors.time_share_percent}>
              <input {...aria("time_share_percent")} className={cls("time_share_percent")} inputMode="decimal" value={form.time_share_percent} onChange={(e) => set("time_share_percent", e.target.value)} />
            </Field>
          </div>
        </Section>

        <Section title="Costs by year" help="One row per claim year, up to five (this year and four earlier). Personnel costs are for the time spent on the project, so they must already reflect the share of time above.">
          {errors.years && <p className="err">{errors.years}</p>}
          {form.years.map((row, i) => (
            <div key={i} className="grid gap-4 border-b border-line pb-6 sm:grid-cols-[110px_repeat(3,minmax(0,1fr))_auto]">
              <Field name={`years.${i}.year`} label="Year" error={errors[`years.${i}.year`]}>
                <select {...aria(`years.${i}.year`)} className={cls(`years.${i}.year`)} value={row.year} onChange={(e) => setYear(i, "year", e.target.value)}>
                  {[...new Set([...yearOptions, Number(row.year)].filter(Boolean))].sort().map((y) => <option key={y} value={y}>{y}</option>)}
                </select>
              </Field>
              <Field name={`years.${i}.personnel`} label="Personnel (EUR)" error={errors[`years.${i}.personnel`]}>
                <input {...aria(`years.${i}.personnel`)} className={cls(`years.${i}.personnel`)} inputMode="decimal" value={row.personnel} onChange={(e) => setYear(i, "personnel", e.target.value)} />
              </Field>
              <Field name={`years.${i}.contractors`} label="Contractors (EUR)" error={errors[`years.${i}.contractors`]}>
                <input {...aria(`years.${i}.contractors`)} className={cls(`years.${i}.contractors`)} inputMode="decimal" placeholder="0" value={row.contractors} onChange={(e) => setYear(i, "contractors", e.target.value)} />
              </Field>
              <Field name={`years.${i}.depreciation`} label="Depreciation (EUR)" error={errors[`years.${i}.depreciation`]}>
                <input {...aria(`years.${i}.depreciation`)} className={cls(`years.${i}.depreciation`)} inputMode="decimal" placeholder="0" value={row.depreciation} onChange={(e) => setYear(i, "depreciation", e.target.value)} />
              </Field>
              <div className="flex items-end">
                {form.years.length > 1 && (
                  <button type="button" className="link" aria-label={`Remove year row ${i + 1}`}
                    onClick={() => setForm((f) => ({ ...f, years: f.years.filter((_, j) => j !== i) }))}>Remove</button>
                )}
              </div>
            </div>
          ))}
          <div className="flex items-center gap-4">
            <button type="button" className="btn-quiet" disabled={form.years.length >= MAX_YEARS}
              onClick={() => {
                const used = new Set(form.years.map((y) => y.year));
                const next = [...yearOptions].reverse().find((y) => !used.has(String(y))) ?? currentYear;
                setForm((f) => ({ ...f, years: [...f.years, emptyYear(next)] }));
              }}>Add another year</button>
            <p className="hint">Contractor costs count at 70%. Depreciation counts only for equipment used solely for this project.</p>
          </div>
        </Section>

        {confirmation && (
          <div className="mb-6 space-y-4" role="alert">
            <h2 className="h-section">The R&amp;D check says this is unlikely to qualify</h2>
            <p className="text-sm">{confirmation.headline}</p>
            {confirmation.routine_signals.length > 0 && (
              <p className="text-sm text-muted">
                Routine-work wording found: {confirmation.routine_signals.map((e) => `"${e.phrase}" (${e.field})`).join(", ")}.
              </p>
            )}
            <Warning>You know the client better than a keyword check does. If you still want a draft, it will carry a clear warning.</Warning>
            <div className="flex gap-4">
              <button type="button" className="btn" disabled={pending} onClick={() => void submit(true)}>{pending ? "Creating…" : "Create the draft anyway"}</button>
              <button type="button" className="btn-quiet" onClick={() => setConfirmation(null)}>Keep editing</button>
            </div>
          </div>
        )}

        <div className="flex items-center gap-4 border-t border-line pt-6">
          <button type="submit" className="btn" disabled={pending}>{pending && !confirmation ? "Working…" : submitLabel}</button>
          {onCancel && <button type="button" className="btn-quiet" onClick={onCancel} disabled={pending}>Cancel</button>}
        </div>
      </div>

      <LivePanel form={form} />
    </form>
  );
}
