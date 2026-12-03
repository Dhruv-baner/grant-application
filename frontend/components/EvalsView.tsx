"use client";
import { useMemo, useState } from "react";
import { when } from "@/lib/format";
import type { EvalReport, EvalRow, EvalSummary, FeedbackSummary, SavedEvalRun, Verdict } from "@/lib/types";
import { BarRows, type Row } from "./Bars";

const WORD: Record<string, string> = {
  likely_rd: "R&D", unlikely: "Routine", borderline: "Borderline", needs_info: "Asked for more information", not_eligible: "Not eligible", no_answer: "No usable answer",
};
const wordOf = (v: Verdict | string | null | undefined) => WORD[v ?? "no_answer"] ?? String(v);
const POLICY_LABEL: Record<string, string> = {
  rules_only: "Rules only", ai_prevails: "AI prevails when its quotes check out (what the tool does)", more_cautious: "The more cautious of the two",
};
const TARGET_LABEL: Record<string, string> = {
  reviewer_point: "Reviewer points", question: "Questions to ask the client", verdict: "R&D answers", rewrite: "AI rewrites", translation: "German versions",
};
const pctText = (x: number) => `${Math.round(x * 100)}%`;

function Head({ children, right = false }: { children: React.ReactNode; right?: boolean }) {
  return <th scope="col" className={`py-2 pr-4 font-normal ${right ? "text-right" : "text-left"}`}>{children}</th>;
}

function ScoreRow({ label, note, s }: { label: string; note?: string; s: EvalSummary }) {
  const b = s.buckets;
  return (
    <tr className="border-b border-line">
      <th scope="row" className="py-2 pr-4 text-left font-medium">{label}{note && <span className="block text-xs font-normal text-muted">{note}</span>}</th>
      <td className="num py-2 pr-4 text-right font-semibold">{s.correct} of {s.n}<span className="block text-xs font-normal text-muted">{pctText(s.accuracy)}</span></td>
      <td className="num py-2 pr-4 text-right">{b.needs_info + b.off}</td>
      <td className="num py-2 text-right">{b.costly_green + b.costly_red}</td>
    </tr>
  );
}

/** What the label was against what the method said, for one method. */
function Matrix({ title, s }: { title: string; s: EvalSummary }) {
  const said = ["likely_rd", "unlikely", "borderline", "needs_info"];
  return (
    <div className="overflow-x-auto text-sm">
      <table className="w-full min-w-[420px]">
        <caption className="mb-2 text-left font-medium">{title}</caption>
        <thead>
          <tr className="border-b border-ink text-xs text-muted">
            <Head>The label was</Head>{said.map((v) => <Head key={v} right>Said {wordOf(v)}</Head>)}
          </tr>
        </thead>
        <tbody>
          {["likely_rd", "unlikely", "borderline"].map((t) => (
            <tr key={t} className="border-b border-line">
              <th scope="row" className="py-2 pr-4 text-left font-medium">{wordOf(t)}</th>
              {said.map((v) => {
                const n = s.confusion[t]?.[v] ?? 0;
                return <td key={v} className={`num py-2 pr-4 text-right ${v === t ? "font-semibold" : n ? "" : "text-muted"}`}>{n}</td>;
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function CaseRow({ r, ai, model }: { r: EvalRow; ai: Verdict | null | undefined; model?: string }) {
  const rulesOk = r.rules === r.truth, aiOk = ai === r.truth;
  return (
    <details className="border-b border-line">
      <summary className="grid cursor-pointer items-baseline gap-x-4 gap-y-1 py-4 text-sm sm:grid-cols-[90px_minmax(0,1fr)_130px_130px_130px]">
        <span className="font-medium">{r.id}</span>
        <span className="text-muted">{r.split === "frozen" ? "Test set" : "Used while building"}</span>
        <span><span className="block text-xs text-muted">Label</span>{wordOf(r.truth)}</span>
        <span className={rulesOk ? "" : "font-medium text-bad"}><span className="block text-xs font-normal text-muted">Rules</span>{wordOf(r.rules)}</span>
        {model ? <span className={aiOk ? "" : "font-medium text-bad"}><span className="block text-xs font-normal text-muted">AI</span>{wordOf(ai)}</span> : <span />}
      </summary>
      <div className="space-y-4 pb-6 pt-2 text-sm">
        <p className="max-w-prose"><strong className="font-semibold">Why this label</strong> {r.why}</p>
        <dl className="max-w-prose space-y-2">
          {(["problem", "uncertainty", "novelty", "approach"] as const).map((k) => r.request[k] && (
            <div key={k}><dt className="text-xs text-muted">{{ problem: "The problem", uncertainty: "What is uncertain", novelty: "What is new", approach: "How they work on it" }[k]}</dt><dd className="font-serif text-base">{r.request[k]}</dd></div>
          ))}
        </dl>
      </div>
    </details>
  );
}

interface Props {
  report: EvalReport;
  aiRun?: SavedEvalRun | null;
  aiEnabled: boolean;
  onRunAi: (scope: "frozen" | "all") => void;
  runningAi: boolean;
  aiError?: string | null;
  onRerun: () => void;
  rerunning: boolean;
  feedback?: FeedbackSummary | null;
}

export function EvalsView({ report, aiRun, aiEnabled, onRunAi, runningAi, aiError, onRerun, rerunning, feedback }: Props) {
  const [onlyWrong, setOnlyWrong] = useState(false);
  const model = aiRun?.model;
  const aiBy = useMemo(() => Object.fromEntries((aiRun?.report.rows ?? []).map((r) => [r.id, model ? r.ai[model] : undefined])), [aiRun, model]);
  const rows = useMemo(() => report.rows.filter((r) => !onlyWrong || r.rules !== r.truth || (model && aiBy[r.id] !== r.truth)), [report, onlyWrong, model, aiBy]);

  const rules = report.splits.rules.frozen;
  const ai = aiRun?.report.splits.ai?.frozen;
  const both = aiRun?.report.splits.final?.frozen;
  const hasAi = !!ai && ai.n > 0;
  const total = rules.n;
  const accuracyRows: Row[] = [
    { label: "Rules", value: rules.accuracy, max: 1, tone: "muted", text: pctText(rules.accuracy), note: "Keyword checklist, free and instant" },
    ...(hasAi ? [{ label: `AI, ${model}`, value: ai!.accuracy, max: 1, tone: "accent" as const, text: pctText(ai!.accuracy) }] : []),
    ...(both && hasAi ? [{ label: "Rules and AI together", value: both.accuracy, max: 1, tone: "ink" as const, text: pctText(both.accuracy), note: "What the tool shows when the AI is enabled" }] : []),
  ];

  return (
    <div className="space-y-10">
      <section className="space-y-6" aria-label="Scorecard">
        <div className="space-y-2">
          <h2 className="font-serif text-lg font-semibold">Measured on {total} cases</h2>
          <p className="max-w-prose text-sm text-muted">Each case is clearly R&amp;D, clearly routine work, or genuinely borderline. They were written before the rules were improved and were not used to improve them. A costly mistake is routine work called R&amp;D, or real R&amp;D called routine. "Off by one step or unsure" counts the safe misses: borderline instead of R&amp;D, or a request for more information.</p>
        </div>
        <div className="overflow-x-auto text-sm">
          <table className="w-full min-w-[520px]">
            <caption className="sr-only">Results on the test cases</caption>
            <thead>
              <tr className="border-b border-ink text-xs text-muted"><Head>Method</Head><Head right>Right</Head><Head right>Off by one step or unsure</Head><th scope="col" className="py-2 text-right font-normal">Costly mistakes</th></tr>
            </thead>
            <tbody>
              <ScoreRow label="Rules" note="Keyword checklist. Free and instant." s={rules} />
              {hasAi && <ScoreRow label={`AI, ${model}`} note={`Measured ${when(aiRun!.created_at)}`} s={ai!} />}
              {both && hasAi && <ScoreRow label="Rules and AI together" note="What the tool shows when the AI is enabled" s={both} />}
            </tbody>
          </table>
        </div>
        <BarRows caption="How often each method is right" rows={accuracyRows} />
      </section>

      <section className="space-y-4 border-t border-line pt-6" aria-label="The AI check">
        <h2 className="font-serif text-lg font-semibold">The AI check</h2>
        {!hasAi && <p className="max-w-prose text-sm">The AI has not been measured on these cases yet.</p>}
        <div className="flex flex-wrap items-center gap-x-6 gap-y-2">
          <button className="btn" disabled={!aiEnabled || runningAi} onClick={() => onRunAi("frozen")}>
            {runningAi ? "Measuring…" : hasAi ? "Measure the AI again" : `Measure the AI on these ${total} cases`}
          </button>
          {!runningAi && <button className="link text-sm" disabled={!aiEnabled} onClick={() => onRunAi("all")}>Measure all {report.n_cases} cases instead</button>}
        </div>
        {runningAi && <p className="text-sm text-muted" role="status">Asking the AI about each case. This takes a minute or two. Please keep this page open.</p>}
        {!runningAi && <p className="max-w-prose text-xs text-muted">One AI call per case, so {total} for the test cases. It costs a few cents and counts against today's limit. The result is saved, and it can be repeated after a few minutes.</p>}
        {!aiEnabled && <p className="text-sm text-muted">Disabled. No API key is set, so the AI cannot be measured.</p>}
        {aiError && <p className="err" role="alert">{aiError}</p>}
      </section>

      <section className="space-y-6 border-t border-line pt-6">
        <h2 className="font-serif text-lg font-semibold">What each method said</h2>
        <Matrix title="Rules" s={rules} />
        {hasAi && <Matrix title={`AI, ${model}`} s={ai!} />}
      </section>

      {aiRun?.report.policies && aiRun.report.ai && (
        <section className="space-y-4 border-t border-line pt-6">
          <h2 className="font-serif text-lg font-semibold">How the rules and the AI are combined</h2>
          <p className="max-w-prose text-sm text-muted">The same answers, combined three ways. The tool uses the second way.</p>
          <div className="overflow-x-auto text-sm">
            <table className="w-full min-w-[560px]">
              <thead><tr className="border-b border-ink text-xs text-muted"><Head>Way of combining</Head><Head right>Accuracy</Head><Head right>Routine called R&amp;D</Head><th scope="col" className="py-2 text-right font-normal">R&amp;D called routine</th></tr></thead>
              <tbody>
                {Object.entries(aiRun.report.policies[aiRun.report.ai.primary]).map(([name, p]) => (
                  <tr key={name} className="border-b border-line">
                    <th scope="row" className="py-2 pr-4 text-left font-medium">{POLICY_LABEL[name] ?? name}{name === aiRun.report.policy_choice && <span className="block text-xs font-normal text-muted">Best on these cases</span>}</th>
                    <td className="num py-2 pr-4 text-right">{pctText(p.accuracy)}</td><td className="num py-2 pr-4 text-right">{p.false_green}</td><td className="num py-2 text-right">{p.false_red}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {feedback && feedback.total > 0 && (
        <section className="space-y-6 border-t border-line pt-6">
          <h2 className="font-serif text-lg font-semibold">What consultants said was useful</h2>
          <p className="max-w-prose text-sm text-muted">Every "Yes" and "No" next to an AI suggestion in the app is counted here. {feedback.total} mark{feedback.total === 1 ? "" : "s"} so far.</p>
          <BarRows caption="Suggestions marked useful" rows={Object.entries(feedback.targets).map(([t, v]) => {
            const n = v.useful + v.not_useful;
            return { label: TARGET_LABEL[t] ?? t, value: v.useful, max: Math.max(1, n), tone: "accent" as const, text: `${v.useful} of ${n}` };
          })} />
        </section>
      )}

      {report.faithfulness && (
        <section className="space-y-4 border-t border-line pt-6">
          <h2 className="font-serif text-lg font-semibold">The draft stays faithful</h2>
          <p className="text-sm"><span className="num font-semibold">{report.faithfulness.passed} of {report.faithfulness.checked}</span> template drafts pass every check.</p>
          <ul className="list-disc space-y-1 pl-6 text-sm text-muted">{report.faithfulness.checks.map((c) => <li key={c}>{c}</li>)}</ul>
          {report.faithfulness.failures.map((f, i) => <p key={i} className="text-sm"><strong className="font-semibold text-bad">{f.case}</strong> {f.problem}</p>)}
        </section>
      )}

      {report.robustness && (
        <section className="space-y-4 border-t border-line pt-6">
          <h2 className="font-serif text-lg font-semibold">Awkward input</h2>
          <p className="text-sm"><span className="num font-semibold">{report.robustness.passed} of {report.robustness.checked}</span> odd inputs go through the check, the draft, Word and PDF without a crash.</p>
          <details className="text-sm"><summary className="cursor-pointer text-muted">What was tried</summary>
            <ul className="mt-2 space-y-1">{report.robustness.results.map((r) => <li key={r.case}>{r.ok ? "Handled" : <strong className="font-semibold text-bad">Failed</strong>}: {r.case}</li>)}</ul>
          </details>
        </section>
      )}

      <section className="space-y-4 border-t border-line pt-6">
        <details>
          <summary className="cursor-pointer text-sm font-medium">Every case, {report.n_cases} in all</summary>
          <div className="mt-4 space-y-4">
            <label className="flex items-center gap-2 text-sm"><input type="checkbox" className="h-4 w-4 accent-accent" checked={onlyWrong} onChange={(e) => setOnlyWrong(e.target.checked)} />Only cases someone got wrong</label>
            <p className="text-xs text-muted">Open a case to read what the client wrote and why it has its label.</p>
            <div className="border-t border-line">{rows.map((r) => <CaseRow key={r.id} r={r} ai={aiBy[r.id]} model={model} />)}</div>
            {rows.length === 0 && <p className="text-sm text-muted">Nothing here: nobody got a case wrong.</p>}
          </div>
        </details>
        <details>
          <summary className="cursor-pointer text-sm font-medium">About these cases</summary>
          <div className="mt-4 max-w-prose space-y-2 text-sm text-muted">
            <p>{report.label_source}</p>
            <p>{total} of them are the test cases above. The other {report.n_cases - total} were used while the rules and the AI's instructions were being improved, so their results look better than they should and are not used for the scorecard. With {total} test cases, a gap of two or three is noise.</p>
            <p className="text-xs">Rules run {when(report.generated_at)}, prompts version {report.prompt_version}, signal list version {report.signals_version}.</p>
          </div>
        </details>
        <div className="flex items-center gap-4"><button className="btn-quiet" onClick={onRerun} disabled={rerunning}>{rerunning ? "Running…" : "Run the rules check again"}</button><span className="text-xs text-muted">Free. Shows fresh numbers and does not save them.</span></div>
      </section>
    </div>
  );
}
