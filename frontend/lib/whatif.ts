import { emptyForm, formFromIntake, liveBodies, parseMoney } from "./form";
import type { Intake } from "./types";

export interface WhatIf { personnel: string; contractors: string; depreciation: string; employees: string; revenue: string }

/** The figures of the latest claim year, as text, ready to be changed. */
export function startingPoint(intake: Intake): WhatIf {
  const y = intake.years[intake.years.length - 1];
  return { personnel: y.personnel, contractors: y.contractors, depreciation: y.depreciation, employees: String(intake.employees), revenue: intake.annual_revenue };
}

/** A calculation request for the changed figures, or the reason it cannot be made. Nothing is saved. */
export function whatIfBody(intake: Intake, w: WhatIf): { body: unknown } | { error: string } {
  for (const [name, v] of [["Personnel", w.personnel], ["Contractors", w.contractors], ["Depreciation", w.depreciation], ["Revenue", w.revenue]] as const) {
    if (parseMoney(v) === undefined) return { error: `${name}: use digits only, for example 280000.` };
  }
  if (!/^\d{1,9}$/.test(w.employees.trim()) || Number(w.employees) < 1) return { error: "Employees: enter a whole number, 1 or more." };
  if (parseMoney(w.personnel) === null) return { error: "Personnel: enter a figure (0 if none)." };
  const form = formFromIntake(intake);
  const last = form.years.length - 1;
  form.years[last] = { ...form.years[last], personnel: w.personnel, contractors: w.contractors, depreciation: w.depreciation };
  form.employees = w.employees;
  form.annual_revenue = w.revenue;
  const calc = liveBodies(form).calc;
  return calc ? { body: calc } : { error: "That combination cannot be calculated." };
}

export const isChanged = (a: WhatIf, b: WhatIf) => (Object.keys(a) as (keyof WhatIf)[]).some((k) => a[k].trim() !== b[k].trim());
export { emptyForm };
