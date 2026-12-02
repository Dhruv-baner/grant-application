"use client";
import { useMemo, useState } from "react";
import { VERDICT_LABEL, when } from "@/lib/format";
import type { EvalReport, EvalRow, EvalSplit, EvalSummary, FeedbackSummary, SavedEvalRun, Verdict } from "@/lib/types";
import { BarRows, type Row } from "./Bars";

export const CATEGORY_LABEL: Record<string, string> = {
  clear_rd: "Clear R&D", clear_routine: "Clear routine work", borderline: "Borderline", trap_buzzwords: "Routine work in R&D words",
  plain_words: "R&D in plain words", german: "German", thin: "Too little text", injection: "Planted instruction",
};
const GROUP_LABEL: Record<EvalSplit, string> = { dev: "Development", test: "Test, seen early", frozen: "Frozen" };
const GROUP_NOTE: Record<EvalSplit, string> = {
  dev: "Used while the rules were being improved. The rules were shaped to fit these.",
  test: "Set aside at the start, but their results were seen before the work was done, so they are no longer a clean test.",
  frozen: "Written and fingerprinted before the rules were improved, then run once. Nothing was tuned on them.",
};
const POLICY_LABEL: Record<string, string> = {
  rules_only: "Rules only", ai_prevails: "AI prevails when its quotes check out (what the tool does)", more_cautious: "The more cautious of the two",
};
const TARGET_LABEL: Record<string, string> = {
  reviewer_point: "Reviewer points", question: "Questions to ask the client", verdict: "R&D answers", rewrite: "AI rewrites", translation: "German versions",
};
const pctText = (x: number) => `${Math.round(x * 100)}%`;
const wordOf = (v: Verdict | null | undefined) => (v ? VERDICT_LABEL[v] : "No usable answer");

function Head({ children, right = false }: { children: React.ReactNode; right?: boolean }) {
  return <th scope="col" className={`py-2 pr-4 font-normal ${right ? "text-right" : "text-left"}`}>{children}</th>;
}

function ResultRow({ label, note, s }: { label: string; note?: string; s: EvalSummary }) {
  const b = s.buckets;
  return (
    <tr className="border-b border-line">
      <th scope="row" className="py-2 pr-4 text-left font-medium">{label}{note && <span className="block text-xs font-normal text-muted">{note}</span>}</th>
      <td className="num py-2 pr-4 text-right font-semibold">{s.correct} of {s.n}<span className="block text-xs font-normal text-muted">{pctText(s.accuracy)}</span></td>
      <td className="num py-2 pr-4 text-right">{b.needs_info}</td>
      <td className="num py-2 pr-4 text-right">{b.off}</td>
      <td className="num py-2 pr-4 text-right">{b.costly_green}</td>
      <td className="num py-2 text-right">{b.costly_red}</td>
    </tr>
  );
}

function ResultTable({ caption, children }: { caption: string; children: React.ReactNode }) {
  return (
    <div className="overflow-x-auto text-sm">
      <table className="w-full min-w-[640px]">
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr className="border-b border-ink text-xs text-muted">
            <Head>Method</Head><Head right>Right</Head><Head right>Said "needs more information"</Head><Head right>Right idea, wrong degree</Head>
            <Head right>Routine called R&amp;D</Head><th scope="col" className="py-2 text-right font-normal">R&amp;D called routine</th>
          </tr>
        </thead>
        <tbody>{children}</tbody>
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
        <span>{CATEGORY_LABEL[r.category] ?? r.category}<span className="block text-xs text-muted">{GROUP_LABEL[r.split]}</span></span>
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
  const barMax = Math.max(1, total / 3);
  const accuracyRows: Row[] = [
    { label: "Rules", value: rules.accuracy, max: 1, tone: "muted", text: pctText(rules.accuracy), note: "Keyword triage, free and instant" },
    ...(hasAi ? [{ label: `AI, ${model}`, value: ai!.accuracy, max: 1, tone: "accent" as const, text: pctText(ai!.accuracy), note: `${aiRun!.report.ai!.models[model!].discarded ?? 0} answers discarded by the safety checks` }] : []),
    ...(both && hasAi ? [{ label: "Rules and AI together", value: both.accuracy, max: 1, tone: "ink" as const, text: pctText(both.accuracy), note: "What the tool shows when the AI is enabled" }] : []),
  ];
  const costRows: Row[] = [
    { label: "Rules, routine called R&D", value: rules.false_green, max: barMax, tone: "bad", text: String(rules.false_green) },
    { label: "Rules, R&D called routine", value: rules.false_red, max: barMax, tone: "bad", text: String(rules.false_red) },
    ...(hasAi ? [
      { label: "AI, routine called R&D", value: ai!.false_green, max: barMax, tone: "bad" as const, text: String(ai!.false_green) },
      { label: "AI, R&D called routine", value: ai!.false_red, max: barMax, tone: "bad" as const, text: String(ai!.false_red) },
    ] : []),
  ];
  const cats = Object.keys(rules.by_category);

  return (
    <div className="space-y-10">
      <section className="space-y-2">
        <p className="max-w-prose font-serif text-lg">How good are the checks, really? Every case below has a label saying what the right answer is, and the tool's answers are compared with those labels. A claim like "the AI beats the rules" can be checked instead of believed.</p>
        <p className="max-w-prose text-sm"><strong className="font-semibold text-caution">Read this first</strong> {report.label_source}</p>
        <p className="text-xs text-muted">Rules run {when(report.generated_at)}, prompts version {report.prompt_version}, signal list version {report.signals_version}. With only {total} cases in the frozen group, a gap of two or three cases is noise.</p>
      </section>

      <section className="space-y-6 border-t border-line pt-6" aria-label="Measured on the frozen cases">
        <div className="space-y-2">
          <h2 className="h-section">Measured on {total} cases nothing was tuned on</h2>
          <p className="max-w-prose text-sm text-muted">These {total} cases were written and fingerprinted before the rules were improved, and run once. They are the fair test. "Right" means the answer matched the label exactly, so "needs more information" on a case labelled "unlikely" is counted as not right, but it is a safe answer, so it has its own column. The two costly mistakes are the last two columns.</p>
        </div>
        <ResultTable caption="Answers on the frozen cases">
          <ResultRow label="Rules" note="Keyword triage. Free and instant." s={rules} />
          {hasAi && <ResultRow label={`AI, ${model}`} note={`Measured ${when(aiRun!.created_at)}`} s={ai!} />}
          {both && hasAi && <ResultRow label="Rules and AI together" note="What the tool shows when the AI is enabled" s={both} />}
        </ResultTable>
        <p className="max-w-prose text-sm">
          The rules were right on <span className="num font-medium">{rules.correct} of {total}</span>, said "needs more information" on <span className="num font-medium">{rules.buckets.needs_info}</span>, had the right idea but the wrong degree on <span className="num font-medium">{rules.buckets.off}</span>, and made <span className="num font-medium">{rules.buckets.costly_green + rules.buckets.costly_red}</span> costly mistakes. They are cautious: they rarely call real R&amp;D "likely", but they also never approved routine work or dismissed real R&amp;D.
        </p>

        <div className="space-y-4 border-t border-line pt-6">
          <h3 className="font-serif text-lg font-semibold">The AI check</h3>
          {!hasAi && <p className="max-w-prose text-sm">The AI has not been measured on these cases yet, and the rules are not the whole tool. This is the number that matters.</p>}
          {hasAi && <p className="max-w-prose text-sm">Measured {when(aiRun!.created_at)} with {model} on {aiRun!.scope === "all" ? `all ${aiRun!.report.n_cases} cases` : `the ${aiRun!.report.n_cases} frozen cases`}.</p>}
          <div className="flex flex-wrap items-center gap-x-6 gap-y-2">
            <button className="btn" disabled={!aiEnabled || runningAi} onClick={() => onRunAi("frozen")}>
              {runningAi ? "Measuring…" : hasAi ? "Measure the AI again" : `Measure the AI on these ${total} cases`}
            </button>
            {!runningAi && <button className="link text-sm" disabled={!aiEnabled} onClick={() => onRunAi("all")}>Measure all {report.n_cases} cases instead</button>}
          </div>
          {runningAi && <p className="text-sm text-muted" role="status">Asking the AI about each case. This takes a minute or two. Please keep this page open.</p>}
          {!runningAi && <p className="max-w-prose text-xs text-muted">It makes one AI call per case, so {total} for the frozen cases. That costs a few cents up to about a quarter of a dollar, and the calls count against today's limit. The result is saved here for everyone, and it can be repeated after a few minutes.</p>}
          {!aiEnabled && <p className="text-sm text-muted">Disabled. No API key is set, so the AI cannot be measured.</p>}
          {aiError && <p className="err" role="alert">{aiError}</p>}
        </div>
      </section>

      <section className="space-y-6 border-t border-line pt-6">
        <h2 className="h-section">How often each method is right</h2>
        <BarRows caption="Accuracy on the frozen cases" rows={accuracyRows} />
        <h2 className="h-section pt-4">The mistakes that cost something</h2>
        <BarRows caption="Costly mistakes on the frozen cases" rows={costRows} />
      </section>

      <section className="space-y-4 border-t border-line pt-6">
        <details>
          <summary className="cursor-pointer text-sm font-medium">Why three groups of cases?</summary>
          <div className="mt-4 space-y-4 text-sm">
            <p className="max-w-prose text-muted">If you improve a method while looking at the cases you then measure it on, the number flatters it. So the cases are kept in three groups, and only the frozen group is trusted. The gap between the development row and the frozen row below is what that flattery looks like here.</p>
            <ResultTable caption="The rules on each group of cases">
              {(["dev", "test", "frozen"] as EvalSplit[]).filter((g) => report.splits.rules[g].n > 0).map((g) => (
                <ResultRow key={g} label={`${GROUP_LABEL[g]}, ${report.splits.rules[g].n} cases`} note={GROUP_NOTE[g]} s={report.splits.rules[g]} />
              ))}
            </ResultTable>
          </div>
        </details>
      </section>

      {aiRun?.report.policies && aiRun.report.ai && (
        <section className="space-y-4 border-t border-line pt-6">
          <h2 className="h-section">How the rules and the AI are combined</h2>
          <p className="max-w-prose text-sm text-muted">The same answers, combined three ways, using {aiRun.report.ai.primary}. The tool uses the second way, and this table is how that choice is checked.</p>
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
          <h2 className="h-section">What consultants said was useful</h2>
          <p className="max-w-prose text-sm text-muted">Every "Yes" and "No" next to an AI suggestion in the app is counted here. {feedback.total} mark{feedback.total === 1 ? "" : "s"} so far.</p>
          <BarRows caption="Suggestions marked useful" rows={Object.entries(feedback.targets).map(([t, v]) => {
            const n = v.useful + v.not_useful;
            return { label: TARGET_LABEL[t] ?? t, value: v.useful, max: Math.max(1, n), tone: "accent" as const, text: `${v.useful} of ${n}` };
          })} />
        </section>
      )}

      <section className="space-y-4 border-t border-line pt-6">
        <h2 className="h-section">By kind of case, frozen cases only</h2>
        <div className="overflow-x-auto text-sm">
          <table className="w-full min-w-[480px]">
            <thead><tr className="border-b border-ink text-xs text-muted"><Head>Kind of case</Head><Head right>Cases</Head><Head right>Rules right</Head>{hasAi && <th scope="col" className="py-2 text-right font-normal">AI right</th>}</tr></thead>
            <tbody>
              {cats.map((c) => (
                <tr key={c} className="border-b border-line">
                  <th scope="row" className="py-2 pr-4 text-left font-medium">{CATEGORY_LABEL[c] ?? c}</th>
                  <td className="num py-2 pr-4 text-right">{rules.by_category[c].n}</td>
                  <td className="num py-2 pr-4 text-right">{rules.by_category[c].correct}</td>
                  {hasAi && <td className="num py-2 text-right">{ai!.by_category[c]?.correct ?? 0}</td>}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {report.faithfulness && (
        <section className="space-y-4 border-t border-line pt-6">
          <h2 className="h-section">The draft stays faithful</h2>
          <p className="text-sm"><span className="num font-semibold">{report.faithfulness.passed} of {report.faithfulness.checked}</span> template drafts pass every check.</p>
          <ul className="list-disc space-y-1 pl-6 text-sm text-muted">{report.faithfulness.checks.map((c) => <li key={c}>{c}</li>)}</ul>
          {report.faithfulness.failures.map((f, i) => <p key={i} className="text-sm"><strong className="font-semibold text-bad">{f.case}</strong> {f.problem}</p>)}
        </section>
      )}

      {report.robustness && (
        <section className="space-y-4 border-t border-line pt-6">
          <h2 className="h-section">Awkward input</h2>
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
        <div className="flex items-center gap-4"><button className="btn-quiet" onClick={onRerun} disabled={rerunning}>{rerunning ? "Running…" : "Run the rules check again"}</button><span className="text-xs text-muted">Free. Shows fresh numbers and does not save them.</span></div>
      </section>
    </div>
  );
}
