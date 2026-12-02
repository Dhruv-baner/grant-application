import type { FormState, YearRow } from "./form";
import { emptyYear, MAX_YEARS } from "./form";
import type { Suggestion } from "./types";

const TEXT = ["company_description", "problem", "uncertainty", "novelty", "approach"] as const;
const REPLACE = ["company_name", "project_title"] as const;
const SIMPLE = ["employees", "annual_revenue", "project_start_year", "team_headcount", "time_share_percent", "registered_in_germany"] as const;
const COST = /^year\.(\d{4})\.(personnel|contractors|depreciation)$/;

const blankRow = (r: YearRow) => !r.personnel.trim() && !r.contractors.trim() && !r.depreciation.trim();

/** What the form holds now for a suggested field, so the person can see what accepting would replace. */
export function currentValue(form: FormState, s: Suggestion): string {
  const m = COST.exec(s.field);
  if (m) return form.years.find((r) => r.year.trim() === m[1])?.[m[2] as "personnel" | "contractors" | "depreciation"] ?? "";
  return String((form as unknown as Record<string, string>)[s.field] ?? "");
}

/** The form with one suggestion applied. A new text passage is added after what is there, never over it. */
export function applySuggestion(form: FormState, s: Suggestion): FormState {
  const m = COST.exec(s.field);
  if (m) {
    const [, year, key] = m;
    const years = form.years.map((r) => ({ ...r }));
    let row = years.find((r) => r.year.trim() === year);
    if (!row) {
      const blank = years.length === 1 && blankRow(years[0]) ? years[0] : null;
      if (blank) { blank.year = year; row = blank; }
      else if (years.length < MAX_YEARS) { row = emptyYear(Number(year)); years.push(row); }
      else return form;                                           // five years already: leave the form alone
    }
    row[key as "personnel" | "contractors" | "depreciation"] = s.value;
    return { ...form, years };
  }
  const f = s.field as keyof FormState;
  if ((TEXT as readonly string[]).includes(s.field)) {
    const now = String(form[f]).trim();
    if (now.includes(s.value)) return form;                       // already there
    return { ...form, [f]: now ? `${now}\n\n${s.value}` : s.value } as FormState;
  }
  if ((REPLACE as readonly string[]).includes(s.field) || (SIMPLE as readonly string[]).includes(s.field)) {
    return { ...form, [f]: s.value } as FormState;
  }
  return form;
}

export const isKnownField = (field: string) =>
  COST.test(field) || (TEXT as readonly string[]).includes(field) || (REPLACE as readonly string[]).includes(field) || (SIMPLE as readonly string[]).includes(field);
