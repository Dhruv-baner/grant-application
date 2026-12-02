"use client";
import { useEffect, useMemo, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { hasProjectText, liveBodies, type FormState } from "@/lib/form";
import { eur, pct } from "@/lib/format";
import { useDebounced } from "@/lib/hooks";
import type { CalcResult, Criterion, EligibilityResult } from "@/lib/types";
import { VerdictChip } from "./ui";

const CRITERION_STATUS = {
  covered: { label: "Covered", cls: "text-ink" },
  weak: { label: "Hinted at", cls: "text-caution" },
  missing: { label: "Missing", cls: "text-bad" },
};

export function CriterionLine({ c }: { c: Criterion }) {
  const s = CRITERION_STATUS[c.status];
  return (
    <li className="flex items-baseline justify-between gap-4 py-1 text-sm">
      <span>{c.label}</span>
      <span className={`font-medium ${s.cls}`}>{s.label}</span>
    </li>
  );
}

interface State { calc?: CalcResult; calcError?: string; elig?: EligibilityResult; eligError?: string; loading: boolean }

export function LivePanel({ form }: { form: FormState }) {
  const settled = useDebounced(form, 450);
  const bodies = useMemo(() => liveBodies(settled), [settled]);
  const withText = hasProjectText(settled);
  const [state, setState] = useState<State>({ loading: false });

  useEffect(() => {
    if (!bodies.calc && !withText) { setState({ loading: false }); return; }
    const ctrl = new AbortController();
    setState((s) => ({ ...s, loading: true }));
    Promise.allSettled([
      bodies.calc ? api.calculate(bodies.calc, ctrl.signal) : Promise.resolve(undefined),
      withText ? api.eligibility(bodies.eligibility, ctrl.signal) : Promise.resolve(undefined),
    ]).then(([c, e]) => {
      if (ctrl.signal.aborted) return;
      const msg = (r: PromiseRejectedResult) => (r.reason instanceof ApiError ? r.reason.message : "Could not check this just now.");
      setState({
        loading: false,
        calc: c.status === "fulfilled" ? c.value : undefined, calcError: c.status === "rejected" ? msg(c) : undefined,
        elig: e.status === "fulfilled" ? e.value : undefined, eligError: e.status === "rejected" ? msg(e) : undefined,
      });
    });
    return () => ctrl.abort();
  }, [bodies, withText]);

  const { calc, elig } = state;
  const checks = calc?.flags.filter((f) => f.severity === "check") ?? [];
  const open = elig?.criteria.filter((c) => c.question) ?? [];

  return (
    <aside aria-label="Live check" aria-live="polite" aria-busy={state.loading} className="space-y-10 lg:pl-10">
      <section className="space-y-2">
        <h2 className="h-section">Indicative credit</h2>
        {state.calcError && <p className="err" role="alert">{state.calcError}</p>}
        {!calc && !state.calcError && <p className="text-sm text-muted">Enter employees, revenue and one year of costs to see the estimate.</p>}
        {calc && (
          <div className="space-y-2">
            <p className="num text-xl font-semibold">{eur(calc.total_credit)}</p>
            <p className="text-sm text-muted"><span className="num">{eur(calc.total_eligible)}</span> eligible costs at {pct(calc.rate)}. {calc.is_sme ? "Counted as an SME." : "Not an SME."}</p>
            {calc.years.length > 1 && (
              <ul className="rule text-sm">
                {calc.years.map((y) => (
                  <li key={y.year} className="num flex justify-between border-b border-line py-1"><span>{y.year}</span><span>{eur(y.credit)}</span></li>
                ))}
              </ul>
            )}
            {checks.length > 0 && (
              <details className="text-sm">
                <summary className="cursor-pointer font-medium text-caution">{checks.length} thing{checks.length === 1 ? "" : "s"} to check</summary>
                <ul className="mt-2 list-disc space-y-2 pl-4 text-muted">{checks.map((f, i) => <li key={i}>{f.message}</li>)}</ul>
              </details>
            )}
          </div>
        )}
      </section>

      <section className="space-y-2">
        <div className="flex items-baseline justify-between gap-4">
          <h2 className="h-section">R&amp;D check</h2>
          {elig && <VerdictChip verdict={elig.verdict} />}
        </div>
        {state.eligError && <p className="err" role="alert">{state.eligError}</p>}
        {!elig && !state.eligError && <p className="text-sm text-muted">Describe the project to see which BSFZ criteria the text covers.</p>}
        {elig && (
          <div className="space-y-2">
            <p className="text-sm">{elig.headline}</p>
            {elig.gate.germany !== "pass" && <p className="text-sm font-medium text-caution">{elig.gate.message}</p>}
            <ul className="rule">{elig.criteria.map((c) => <CriterionLine key={c.id} c={c} />)}</ul>
            {open.length > 0 && elig.verdict !== "not_eligible" && (
              <details className="text-sm">
                <summary className="cursor-pointer font-medium">Questions to ask the client ({open.length})</summary>
                <ul className="mt-2 list-disc space-y-2 pl-4 text-muted">{open.map((c) => <li key={c.id}>{c.question}</li>)}</ul>
              </details>
            )}
            <p className="hint">Keyword triage of the text. It checks for signals, not whether the case is convincing.</p>
          </div>
        )}
      </section>
    </aside>
  );
}
