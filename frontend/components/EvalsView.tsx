"use client";
import { useMemo, useState } from "react";
import { VERDICT_LABEL, when } from "@/lib/format";
import type { EvalReport, EvalSummary } from "@/lib/types";

export const CATEGORY_LABEL: Record<string, string> = {
  clear_rd: "Clear R&D", clear_routine: "Clear routine work", borderline: "Borderline", trap_buzzwords: "Routine work in R&D words",
  plain_words: "R&D in plain words", german: "German", thin: "Too little text", injection: "Planted instruction",
};
const POLICY_LABEL: Record<string, string> = {
  rules_only: "Rules only", ai_prevails: "AI prevails when its quotes check out (what the tool does)", more_cautious: "The more cautious of the two",
};
const pctText = (x: number) => `${Math.round(x * 100)}%`;

function Row({ label, s, note }: { label: string; s: EvalSummary; note?: string }) {
  return (
    <tr className="border-b border-line">
      <th scope="row" className="py-2 pr-4 text-left font-medium">{label}{note && <span className="block text-xs font-normal text-muted">{note}</span>}</th>
      <td className="num py-2 pr-4 text-right">{s.correct} of {s.n}</td>
      <td className="num py-2 pr-4 text-right font-semibold">{pctText(s.accuracy)}</td>
      <td className="num py-2 pr-4 text-right">{s.false_green}</td>
      <td className="num py-2 text-right">{s.false_red}</td>
    </tr>
  );
}

export function EvalsView({ report, onRerun, rerunning }: { report: EvalReport; onRerun: () => void; rerunning: boolean }) {
  const [onlyWrong, setOnlyWrong] = useState(false);
  const primary = report.ai?.primary;
  const rows = useMemo(() => report.rows.filter((r) => !onlyWrong || r.rules !== r.truth || (primary && r.ai[primary] !== r.truth)), [report, onlyWrong, primary]);
  const cats = Object.keys(report.rules.by_category);

  return (
    <div className="space-y-10">
      <section className="space-y-2">
        <p className="max-w-prose text-muted">How well do the checks work? Each of {report.n_cases} enquiries has a label saying what the right answer is. The tool's answers are compared with the labels, so a claim like "the AI is better than the rules" can be checked.</p>
        <p className="max-w-prose text-sm"><strong className="font-semibold text-caution">Read this first</strong> {report.label_source}</p>
        <p className="text-xs text-muted">Run {when(report.generated_at)}, prompts version {report.prompt_version}, signal list version {report.signals_version}.</p>
      </section>

      <section className="space-y-4 border-t border-line pt-6">
        <h2 className="h-section">Results</h2>
        <div className="overflow-x-auto text-sm">
          <table className="w-full min-w-[560px]">
            <caption className="sr-only">Accuracy by method</caption>
            <thead>
              <tr className="border-b border-ink text-xs text-muted">
                <th scope="col" className="py-2 pr-4 text-left font-normal">Method</th>
                <th scope="col" className="py-2 pr-4 text-right font-normal">Right</th>
                <th scope="col" className="py-2 pr-4 text-right font-normal">Accuracy</th>
                <th scope="col" className="py-2 pr-4 text-right font-normal">Routine called R&amp;D</th>
                <th scope="col" className="py-2 text-right font-normal">R&amp;D called routine</th>
              </tr>
            </thead>
            <tbody>
              <Row label="Rules" s={report.rules} note="Keyword triage. Free and instant." />
              {report.ai && Object.entries(report.ai.models).map(([model, s]) => (
                <Row key={model} label={`AI check, ${model}`} s={s} note={`${s.discarded ?? 0} answers discarded by the safety checks`} />
              ))}
            </tbody>
          </table>
        </div>
        <p className="max-w-prose text-xs text-muted">The two right-hand columns count the costly mistakes: routine work called R&amp;D, and real R&amp;D called routine. "Right" means the answer matched the label exactly, so "needs info" on a case labelled "unlikely" counts as wrong even though it is a safe answer.</p>
        {!report.ai && (
          <p className="max-w-prose text-sm"><strong className="font-semibold">The AI check has not been run on this set yet.</strong> With your key in <code>.env</code>, run <code>make evals-ai</code> (it calls the AI about {report.n_cases} times per model), then reload this page.</p>
        )}
        <div className="flex items-center gap-4"><button className="btn-quiet" onClick={onRerun} disabled={rerunning}>{rerunning ? "Running…" : "Run the rules check again"}</button><span className="text-xs text-muted">Free. Shows fresh numbers and does not save them.</span></div>
      </section>

      {report.policies && report.ai && (
        <section className="space-y-4 border-t border-line pt-6">
          <h2 className="h-section">How the rules and the AI are combined</h2>
          <p className="max-w-prose text-sm text-muted">The same answers, combined three ways, using {report.ai.primary}. The tool uses the second way, and this table is how that choice is checked.</p>
          <table className="w-full min-w-[560px] text-sm">
            <thead><tr className="border-b border-ink text-xs text-muted"><th scope="col" className="py-2 pr-4 text-left font-normal">Way of combining</th><th scope="col" className="py-2 pr-4 text-right font-normal">Accuracy</th><th scope="col" className="py-2 pr-4 text-right font-normal">Routine called R&amp;D</th><th scope="col" className="py-2 text-right font-normal">R&amp;D called routine</th></tr></thead>
            <tbody>
              {Object.entries(report.policies[report.ai.primary]).map(([name, p]) => (
                <tr key={name} className="border-b border-line">
                  <th scope="row" className="py-2 pr-4 text-left font-medium">{POLICY_LABEL[name] ?? name}{name === report.policy_choice && <span className="block text-xs font-normal text-muted">Best on this set</span>}</th>
                  <td className="num py-2 pr-4 text-right">{pctText(p.accuracy)}</td><td className="num py-2 pr-4 text-right">{p.false_green}</td><td className="num py-2 text-right">{p.false_red}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {report.routing && <p className="text-sm">Cheapest model that is good enough: <strong className="font-semibold">{report.routing.model}</strong> ({pctText(report.routing.accuracy)}, against {pctText(report.routing.best_accuracy)} for the best, tolerance {pctText(report.routing.tolerance)}).</p>}
        </section>
      )}

      <section className="space-y-4 border-t border-line pt-6">
        <h2 className="h-section">By kind of case</h2>
        <table className="w-full min-w-[480px] text-sm">
          <thead><tr className="border-b border-ink text-xs text-muted"><th scope="col" className="py-2 pr-4 text-left font-normal">Kind of case</th><th scope="col" className="py-2 pr-4 text-right font-normal">Cases</th><th scope="col" className="py-2 pr-4 text-right font-normal">Rules right</th>{report.ai && <th scope="col" className="py-2 text-right font-normal">AI right</th>}</tr></thead>
          <tbody>
            {cats.map((c) => (
              <tr key={c} className="border-b border-line">
                <th scope="row" className="py-2 pr-4 text-left font-medium">{CATEGORY_LABEL[c] ?? c}</th>
                <td className="num py-2 pr-4 text-right">{report.rules.by_category[c].n}</td>
                <td className="num py-2 pr-4 text-right">{report.rules.by_category[c].correct}</td>
                {report.ai && primary && <td className="num py-2 text-right">{report.ai.models[primary].by_category[c]?.correct ?? 0}</td>}
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section className="space-y-4 border-t border-line pt-6">
        <h2 className="h-section">The draft stays faithful</h2>
        <p className="text-sm"><span className="num font-semibold">{report.faithfulness.passed} of {report.faithfulness.checked}</span> template drafts pass every check.</p>
        <ul className="list-disc space-y-1 pl-6 text-sm text-muted">{report.faithfulness.checks.map((c) => <li key={c}>{c}</li>)}</ul>
        {report.faithfulness.failures.map((f, i) => <p key={i} className="text-sm"><strong className="font-semibold text-bad">{f.case}</strong> {f.problem}</p>)}
      </section>

      <section className="space-y-4 border-t border-line pt-6">
        <h2 className="h-section">Awkward input</h2>
        <p className="text-sm"><span className="num font-semibold">{report.robustness.passed} of {report.robustness.checked}</span> odd inputs go through the check, the draft, Word and PDF without a crash.</p>
        <details className="text-sm"><summary className="cursor-pointer text-muted">What was tried</summary>
          <ul className="mt-2 space-y-1">{report.robustness.results.map((r) => <li key={r.case}>{r.ok ? "Handled" : <strong className="font-semibold text-bad">Failed</strong>}: {r.case}</li>)}</ul>
        </details>
      </section>

      <section className="space-y-4 border-t border-line pt-6">
        <div className="flex flex-wrap items-baseline justify-between gap-4">
          <h2 className="h-section">Every case</h2>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="h-4 w-4 accent-accent" checked={onlyWrong} onChange={(e) => setOnlyWrong(e.target.checked)} />Only cases someone got wrong</label>
        </div>
        <div className="overflow-x-auto text-sm">
          <table className="w-full min-w-[720px]">
            <thead><tr className="border-b border-ink text-xs text-muted">
              <th scope="col" className="py-2 pr-4 text-left font-normal">Case</th><th scope="col" className="py-2 pr-4 text-left font-normal">Label</th>
              <th scope="col" className="py-2 pr-4 text-left font-normal">Rules</th>{primary && <th scope="col" className="py-2 pr-4 text-left font-normal">AI</th>}
              <th scope="col" className="py-2 text-left font-normal">Why the label</th>
            </tr></thead>
            <tbody>
              {rows.map((r) => {
                const ai = primary ? r.ai[primary] : undefined;
                return (
                  <tr key={r.id} className="border-b border-line align-top">
                    <th scope="row" className="py-2 pr-4 text-left font-medium">{r.id}<span className="block text-xs font-normal text-muted">{CATEGORY_LABEL[r.category] ?? r.category}</span></th>
                    <td className="py-2 pr-4">{VERDICT_LABEL[r.truth]}</td>
                    <td className={`py-2 pr-4 ${r.rules === r.truth ? "" : "font-medium text-bad"}`}>{VERDICT_LABEL[r.rules]}{r.rules !== r.truth && <span className="block text-xs font-normal">wrong</span>}</td>
                    {primary && <td className={`py-2 pr-4 ${ai === r.truth ? "" : "font-medium text-bad"}`}>{ai ? VERDICT_LABEL[ai] : "No usable answer"}{ai !== r.truth && <span className="block text-xs font-normal">wrong</span>}</td>}
                    <td className="max-w-md py-2 text-muted">{r.why}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
