import type { Intake } from "./types";

export interface YearRow { year: string; personnel: string; contractors: string; depreciation: string }
export interface FormState {
  company_name: string; company_description: string; employees: string; annual_revenue: string;
  registered_in_germany: "yes" | "no" | "unknown";
  project_title: string; problem: string; uncertainty: string; novelty: string; approach: string;
  project_start_year: string; team_headcount: string; time_share_percent: string;
  years: YearRow[];
}
export type FormErrors = Record<string, string>;

export const MAX_TEXT = 5000;
export const MAX_YEARS = 5;
export const MONEY_HINT = "Use digits only, for example 280000 or 280000.50";

export const emptyYear = (year: number): YearRow => ({ year: String(year), personnel: "", contractors: "", depreciation: "" });

export function emptyForm(currentYear: number): FormState {
  return {
    company_name: "", company_description: "", employees: "", annual_revenue: "", registered_in_germany: "unknown",
    project_title: "", problem: "", uncertainty: "", novelty: "", approach: "",
    project_start_year: "", team_headcount: "", time_share_percent: "", years: [emptyYear(currentYear)],
  };
}

/** "280,000" and "280 000" are accepted. Returns null when blank, undefined when invalid. */
export function parseMoney(raw: string): string | null | undefined {
  const s = raw.trim().replace(/[\s,]/g, "");
  if (s === "") return null;
  return /^\d{1,12}(\.\d{1,2})?$/.test(s) ? s : undefined;
}

function parseWhole(raw: string): number | null | undefined {
  const s = raw.trim();
  if (s === "") return null;
  return /^\d{1,9}$/.test(s) ? Number(s) : undefined;
}

export function formFromIntake(i: Intake): FormState {
  return {
    company_name: i.company_name, company_description: i.company_description, employees: String(i.employees),
    annual_revenue: i.annual_revenue,
    registered_in_germany: i.registered_in_germany === true ? "yes" : i.registered_in_germany === false ? "no" : "unknown",
    project_title: i.project_title ?? "", problem: i.problem, uncertainty: i.uncertainty, novelty: i.novelty, approach: i.approach,
    project_start_year: i.project_start_year ? String(i.project_start_year) : "",
    team_headcount: i.team_headcount ? String(i.team_headcount) : "",
    time_share_percent: i.time_share_percent ? String(i.time_share_percent) : "",
    years: i.years.map((y) => ({ year: String(y.year), personnel: y.personnel, contractors: y.contractors, depreciation: y.depreciation })),
  };
}

export type ToIntake = { ok: true; intake: Intake } | { ok: false; errors: FormErrors };

export function toIntake(f: FormState, currentYear: number): ToIntake {
  const errors: FormErrors = {};

  const name = f.company_name.trim();
  if (!name) errors.company_name = "Enter the company name.";

  const employees = parseWhole(f.employees);
  if (employees === null || employees === undefined || employees < 1) errors.employees = "Enter the number of employees (1 or more).";

  const revenue = parseMoney(f.annual_revenue);
  if (revenue === null || revenue === undefined) errors.annual_revenue = revenue === null ? "Enter the annual revenue." : MONEY_HINT;

  for (const key of ["problem", "uncertainty", "novelty", "approach"] as const) {
    if (f[key].length > MAX_TEXT) errors[key] = `Too long. The limit is ${MAX_TEXT} characters.`;
  }

  const start = parseWhole(f.project_start_year);
  if (start === undefined || (start !== null && (start < 1990 || start > currentYear))) {
    errors.project_start_year = `Enter a year between 1990 and ${currentYear}.`;
  }
  const headcount = parseWhole(f.team_headcount);
  if (headcount === undefined || headcount === 0) errors.team_headcount = "Enter a whole number of people.";
  const share = f.time_share_percent.trim() === "" ? null : Number(f.time_share_percent.trim().replace(",", "."));
  if (share !== null && !(share > 0 && share <= 100)) errors.time_share_percent = "Enter a percentage above 0 and up to 100.";

  const seen = new Set<string>();
  const years: Intake["years"] = [];
  if (f.years.length === 0) errors.years = "Add at least one claim year.";
  f.years.forEach((row, i) => {
    const year = parseWhole(row.year);
    if (year === null || year === undefined) errors[`years.${i}.year`] = "Enter the year.";
    else if (seen.has(row.year.trim())) errors[`years.${i}.year`] = "This year is listed twice.";
    else seen.add(row.year.trim());
    const personnel = parseMoney(row.personnel);
    if (personnel === null) errors[`years.${i}.personnel`] = "Enter personnel costs (0 if none).";
    else if (personnel === undefined) errors[`years.${i}.personnel`] = MONEY_HINT;
    const contractors = parseMoney(row.contractors);
    if (contractors === undefined) errors[`years.${i}.contractors`] = MONEY_HINT;
    const depreciation = parseMoney(row.depreciation);
    if (depreciation === undefined) errors[`years.${i}.depreciation`] = MONEY_HINT;
    if (year && personnel && contractors !== undefined && depreciation !== undefined) {
      years.push({ year, personnel, contractors: contractors ?? "0", depreciation: depreciation ?? "0" });
    }
  });

  if (Object.keys(errors).length) return { ok: false, errors };
  return {
    ok: true,
    intake: {
      company_name: name, company_description: f.company_description.trim(), employees: employees as number,
      annual_revenue: revenue as string,
      registered_in_germany: f.registered_in_germany === "yes" ? true : f.registered_in_germany === "no" ? false : null,
      project_title: f.project_title.trim() || null, problem: f.problem.trim(), uncertainty: f.uncertainty.trim(),
      novelty: f.novelty.trim(), approach: f.approach.trim(),
      project_start_year: start ?? null, team_headcount: headcount ?? null, time_share_percent: share, years,
    },
  };
}

/** Request bodies for the live panel. `calc` is null until the numbers are complete enough to calculate. */
export function liveBodies(f: FormState): { calc: unknown | null; eligibility: unknown } {
  const eligibility = {
    registered_in_germany: f.registered_in_germany === "yes" ? true : f.registered_in_germany === "no" ? false : null,
    problem: f.problem.slice(0, MAX_TEXT), uncertainty: f.uncertainty.slice(0, MAX_TEXT),
    novelty: f.novelty.slice(0, MAX_TEXT), approach: f.approach.slice(0, MAX_TEXT),
  };
  const employees = parseWhole(f.employees);
  const revenue = parseMoney(f.annual_revenue);
  if (!employees || !revenue) return { calc: null, eligibility };
  const years = f.years.flatMap((row) => {
    const year = parseWhole(row.year);
    const personnel = parseMoney(row.personnel);
    const contractors = parseMoney(row.contractors);
    const depreciation = parseMoney(row.depreciation);
    if (!year || !personnel || contractors === undefined || depreciation === undefined) return [];
    return [{ year, personnel, contractors: contractors ?? "0", depreciation: depreciation ?? "0" }];
  });
  if (years.length === 0) return { calc: null, eligibility };

  const start = parseWhole(f.project_start_year);
  const headcount = parseWhole(f.team_headcount);
  const share = f.time_share_percent.trim() === "" ? null : Number(f.time_share_percent.trim().replace(",", "."));
  const calc: Record<string, unknown> = { company: { employees, annual_revenue: revenue }, years };
  if (start) calc.project_start_year = start;
  if (headcount) calc.team_headcount = headcount;
  if (share !== null && share > 0 && share <= 100) calc.time_share_percent = String(share);
  return { calc, eligibility };
}

export const hasProjectText = (f: FormState) => [f.problem, f.uncertainty, f.novelty, f.approach].some((t) => t.trim().length > 0);
