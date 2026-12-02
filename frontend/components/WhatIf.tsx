"use client";
import { useEffect, useMemo, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { eur, eur0 } from "@/lib/format";
import { useDebounced } from "@/lib/hooks";
import type { CalcResult, Intake } from "@/lib/types";
import { isChanged, startingPoint, whatIfBody, type WhatIf } from "@/lib/whatif";
import { Block } from "./ReviewRail";

const FIELDS: { key: keyof WhatIf; label: string }[] = [
  { key: "personnel", label: "Personnel (EUR)" }, { key: "contractors", label: "Contractors (EUR)" }, { key: "depreciation", label: "Depreciation (EUR)" },
  { key: "employees", label: "Employees" }, { key: "revenue", label: "Annual revenue (EUR)" },
];

/** Change a figure and watch the credit move. Nothing here is saved. */
export function WhatIfPanel({ intake, saved }: { intake: Intake; saved: CalcResult }) {
  const start = useMemo(() => startingPoint(intake), [intake]);
  const [w, setW] = useState<WhatIf>(start);
  const [result, setResult] = useState<CalcResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const settled = useDebounced(w, 400);
  const changed = isChanged(w, start);
  const last = intake.years[intake.years.length - 1].year;

  useEffect(() => { setW(start); }, [start]);
  useEffect(() => {
    const made = whatIfBody(intake, settled);
    if ("error" in made) { setError(made.error); setResult(null); return; }
    if (!isChanged(settled, start)) { setResult(null); setError(null); return; }
    const ctrl = new AbortController();
    api.calculate(made.body, ctrl.signal).then((r) => { setResult(r); setError(null); })
      .catch((e) => { if (e?.name !== "AbortError") setError(e instanceof ApiError ? e.message : "Could not calculate that."); });
    return () => ctrl.abort();
  }, [settled, intake, start]);

  const diff = result ? Number(result.total_credit) - Number(saved.total_credit) : 0;
  return (
    <Block title="What if the numbers change?">
      <details className="text-sm">
        <summary className="cursor-pointer text-muted">Try other figures for {last}. Nothing is saved.</summary>
        <div className="mt-4 space-y-4">
          {FIELDS.map((f) => (
            <div key={f.key}>
              <label htmlFor={`wi-${f.key}`} className="label font-normal">{f.label}</label>
              <input id={`wi-${f.key}`} className="input mt-1" inputMode="decimal" value={w[f.key]} onChange={(e) => setW((x) => ({ ...x, [f.key]: e.target.value }))} />
            </div>
          ))}
          {error && <p className="err" role="alert">{error}</p>}
          {result && changed && !error && (
            <div className="space-y-1" aria-live="polite">
              <p className="num font-serif text-lg font-semibold text-accent">{eur0(result.total_credit)}</p>
              <p className="text-muted">
                <span className="num">{diff === 0 ? "No change" : `${diff > 0 ? "+" : "-"}${eur(Math.abs(diff))}`}</span> against the saved {eur0(saved.total_credit)}. {result.is_sme ? "Counted as an SME." : "Not an SME."}
              </p>
              {result.flags.filter((f) => f.severity === "check" && /cap|SME|limit/i.test(f.message)).slice(0, 2).map((f, i) => <p key={i} className="text-xs text-caution">{f.message}</p>)}
            </div>
          )}
          {changed && <button className="link" onClick={() => setW(start)}>Back to the saved figures</button>}
        </div>
      </details>
    </Block>
  );
}
