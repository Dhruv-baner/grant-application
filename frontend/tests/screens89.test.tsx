import { readFileSync } from "node:fs";
import path from "node:path";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { EvalsView } from "@/components/EvalsView";
import { HealthContext } from "@/components/Health";
import { ResearchPanel, ResearchView } from "@/components/ResearchPanel";
import { CompareTable, MatchBlock, NetherlandsChoice } from "@/components/SchemesPanel";
import type { EvalReport, ResearchRun, SavedEvalRun, SchemeMatches, SchemesList } from "@/lib/types";

const fixture = <T,>(n: string): T => JSON.parse(readFileSync(path.join(__dirname, "fixtures", `${n}.json`), "utf8"));
const report: EvalReport = JSON.parse(readFileSync(path.join(__dirname, "../../backend/fixtures/evals/report.json"), "utf8"));
const run = fixture<ResearchRun>("research_run");
const aiRun = fixture<SavedEvalRun>("eval_ai_run");
const match = fixture<SchemeMatches>("schemes_match");
const list = fixture<SchemesList>("schemes_list");
const html = (el: React.ReactElement) => renderToStaticMarkup(el);
const noop = () => {};

const frozen = report.splits.rules.frozen;
const view = (props: Partial<React.ComponentProps<typeof EvalsView>> = {}) =>
  html(<EvalsView report={report} aiEnabled onRunAi={noop} runningAi={false} onRerun={noop} rerunning={false} {...props} />);

describe("the evals page", () => {
  it("starts with the scorecard, with no introduction in front of it", () => {
    const out = view();
    expect(out.indexOf("Measured on 40 cases")).toBeLessThan(out.indexOf("The AI check"));
    for (const gone of ["How good are the checks, really?", "Read this first", "make evals-ai", "Why three groups", "round 1", "Round 1"]) expect(out).not.toContain(gone);
    expect(out.indexOf("Rules run")).toBeGreaterThan(out.indexOf("About these cases"));            // the run details survive, but only inside the closed note
    expect(out).toMatch(/<h2 class="font-serif text-lg font-semibold">Measured on 40 cases<\/h2>/);
  });
  it("shows the results in three columns that anyone can read", () => {
    const out = view();
    const b = frozen.buckets;
    expect(out).toContain(`${frozen.correct} of ${frozen.n}`);
    expect(out).toContain("Off by one step or unsure");
    expect(out).toContain("Costly mistakes");
    expect(out).toContain(`<td class="num py-2 pr-4 text-right">${b.needs_info + b.off}</td>`);
    expect(out).toContain(`<td class="num py-2 text-right">${b.costly_green + b.costly_red}</td>`);
    expect(b.right + b.needs_info + b.off + b.costly_green + b.costly_red).toBe(frozen.n);
  });
  it("explains what counts as a costly mistake in one sentence, and says the cases were not used to improve the rules", () => {
    const out = view();
    expect(out).toContain("routine work called R&amp;D, or real R&amp;D called routine");
    expect(out).toContain("were not used to improve them");
  });
  it("uses three plain words for the answers", () => {
    const out = view();
    for (const w of ["R&amp;D", "Routine", "Borderline"]) expect(out).toContain(w);
    expect(out).not.toMatch(/Likely R&amp;D|Unlikely/);
  });
  it("shows what each method said against what the label was", () => {
    const out = view();
    expect(out).toContain("What each method said");
    expect(out).toContain("The label was");
    for (const w of ["Said R&amp;D", "Said Routine", "Said Borderline", "Said Asked for more information"]) expect(out).toContain(w);
    const rdRow = frozen.confusion.likely_rd;
    expect(out).toContain(`<td class="num py-2 pr-4 text-right font-semibold">${rdRow.likely_rd}</td>`);
  });
  it("keeps the note on where the labels came from, out of the way until it is opened", () => {
    const out = view();
    expect(out).toMatch(/<details><summary[^>]*>About these cases<\/summary>/);
    expect(out).toContain("not by a consultant");
    expect(out).not.toMatch(/<details[^>]* open/);
    expect(out).toContain("a gap of two or three is noise");
  });
  it("offers a button where it used to say to run a command", () => {
    const out = view();
    expect(out).toContain("The AI has not been measured on these cases yet");
    expect(out).toContain("Measure the AI on these 40 cases");
    expect(out).toContain(`Measure all ${report.n_cases} cases instead`);
    expect(out).toContain("One AI call per case");
    expect(out).not.toMatch(/<button[^>]*disabled=""[^>]*>Measure the AI/);
  });
  it("disables the button, and says why, when the AI is disabled", () => {
    const out = view({ aiEnabled: false });
    expect(out).toMatch(/<button[^>]*disabled=""[^>]*>Measure the AI/);
    expect(out).toContain("Disabled. No API key is set, so the AI cannot be measured.");
  });
  it("shows that it is working, and any problem in words", () => {
    const busy = view({ runningAi: true });
    expect(busy).toContain("Measuring…");
    expect(busy).toContain("Asking the AI about each case");
    expect(busy).not.toContain("Measure all");
    expect(view({ aiError: "The AI was measured less than a minute ago." })).toContain('role="alert">The AI was measured less than a minute ago.');
  });
  it("shows the AI beside the rules once it has been measured, with the same columns and its own matrix", () => {
    const out = view({ aiRun });
    const a = aiRun.report.splits.ai!.frozen;
    expect(out).toContain(`AI, ${aiRun.model}`);
    expect(out).toContain(`${a.correct} of ${a.n}`);
    expect(out).toContain("Rules and AI together");
    expect(out).toContain("Measure the AI again");
    expect(out).not.toContain("has not been measured on these cases yet");
    expect((out.match(/The label was/g) ?? []).length).toBe(2);
    expect(a.false_green + a.false_red).toBe(2);
  });
  it("draws one bar per method, with the AI only when it exists", () => {
    const plain = view();
    expect(plain).toContain("How often each method is right");
    expect(plain).toContain(`${Math.round(frozen.accuracy * 100)}%`);
    expect((plain.match(/role="img"/g) ?? []).length).toBe(1);
    expect((view({ aiRun }).match(/role="img"/g) ?? []).length).toBe(3);
  });
  it("shows how the rules and the AI are combined, from the measured run", () => {
    const out = view({ aiRun });
    expect(out).toContain("How the rules and the AI are combined");
    expect(out).toContain("AI prevails when its quotes check out");
    expect(out).toContain("Best on these cases");
    expect(view()).not.toContain("How the rules and the AI are combined");
  });
  it("keeps the long list of cases closed until it is opened, and each case closed inside it", () => {
    const out = view();
    expect(out).toMatch(/<details><summary[^>]*>Every case, 128 in all<\/summary>/);
    expect((out.match(/<details/g) ?? []).length).toBeGreaterThan(report.n_cases);
    expect(out).not.toMatch(/<details[^>]* open/);
    for (const r of report.rows) expect(out).toContain(r.id);
  });
  it("shows inside a case what the client wrote and why it has its label", () => {
    const r = report.rows.find((x) => x.id === "g-rd-01")!;
    const out = view();
    expect(out).toContain("Why this label");
    expect(out).toContain(r.why);
    expect(out).toContain(r.request.uncertainty);
    expect(out).toContain("Test set");
    expect(out).toContain("Used while building");
  });
  it("marks a wrong answer in words and colour, for the rules and for the AI", () => {
    const wrongRules = report.rows.filter((r) => r.rules !== r.truth).length;
    expect((view().match(/font-medium text-bad/g) ?? []).length).toBeGreaterThanOrEqual(wrongRules);
    const wrongAi = aiRun.report.rows.filter((r) => r.ai[aiRun.model] !== r.truth).length;
    expect(wrongAi).toBe(7);
    expect((view({ aiRun }).match(/font-medium text-bad/g) ?? []).length).toBeGreaterThanOrEqual(wrongRules + wrongAi);
  });
  it("can be told the free check is running", () => {
    expect(view({ rerunning: true })).toContain("Running…");
  });
  it("still shows that the drafts stay faithful and awkward input is handled", () => {
    const out = view();
    expect(out).toContain(`${report.faithfulness!.passed} of ${report.faithfulness!.checked}`);
    expect(out).toContain(`${report.robustness!.passed} of ${report.robustness!.checked}`);
  });
});

describe("the schemes page", () => {
  it("shows each scheme with its reasons, questions and what to check", () => {
    const fz = html(<MatchBlock m={match.matches[0]} />);
    expect(fz).toContain("Forschungszulage (FZulG)");
    expect(fz).toContain("Likely fit");
    expect(fz).toContain("Check before relying on this");
    expect(fz).toContain("Questions to ask the client");
    const wbso = html(<MatchBlock m={match.matches[1]} />);
    expect(wbso).toContain("Needs information");
    expect(wbso).toContain("Dutch payroll");
  });
  it("compares the schemes with a source and a checked date on every cell", () => {
    const sources = Object.fromEntries(list.schemes.map((s) => [s.id, s.sources]));
    const out = html(<CompareTable comparison={list.comparison} sources={sources} />);
    for (const a of ["Kind of benefit", "Rate", "Limit", "Who decides", "How to apply", "Timing"]) expect(out).toContain(a);
    expect(out).toContain("36% on the first bracket");
    expect(out).toContain("391,020");
    expect(out).toContain("checked 2026-12-02");
    expect(out).toContain('href="https://www.rvo.nl/subsidie-en-financieringswijzer/wbso"');
    expect(out).toContain("Ignite FDE technical challenge");
  });
  it("asks about the Netherlands and says where the answer came from", () => {
    expect(html(<NetherlandsChoice value={null} from="unknown" onChange={noop} />)).toContain("Not known yet");
    expect(html(<NetherlandsChoice value from="research" onChange={noop} />)).toContain("Taken from a research finding you accepted");
    expect(html(<NetherlandsChoice value={false} from="consultant" onChange={noop} />)).toContain("Your answer.");
  });
});

describe("company research", () => {
  it("shows each finding with its quoted source, a link, and accept and reject", () => {
    const out = html(<ResearchView run={run} busy={false} onDecide={noop} />);
    expect(out).toContain("Germany.");
    expect(out).toContain("Musterfeld Sensorik GmbH is based in Augsburg.");
    expect(out).toContain("&quot;Wir beschäftigen 310 Mitarbeiter&quot;");
    expect(out).toContain('href="https://www.musterfeld.example/ueber-uns"');
    expect((out.match(/>Accept</g) ?? []).length).toBe(3);
    expect(out).toContain("You accepted this.");
    expect(out).toContain("about 310");
    expect(out).toContain("What was searched (1)");
  });
  it("raises the size mismatch as a check, not as a change", () => {
    const out = html(<ResearchView run={run} busy={false} onDecide={noop} />);
    expect(out).toContain("A source says about 310 employees, but the form says 85");
    expect(out).toContain(">Check<");
  });
  it("labels a replay as a replay", () => {
    const out = html(<ResearchView run={{ ...run, cached: true, saved_as: "demo-run" }} busy={false} onDecide={noop} />);
    expect(out).toContain("Saved example");
    expect(out).toContain("was not made for this company");
  });
  it("explains dropped claims and failed searches", () => {
    const out = html(<ResearchView run={{ ...run, dropped: 2, errors: ["Search failed: too_many_requests."] }} busy={false} onDecide={noop} />);
    expect(out).toContain("2 claims dropped because no source backed them");
    expect(out).toContain("Search failed: too_many_requests.");
  });
  it("offers no accept or reject on a nothing-found result", () => {
    const none: ResearchRun = { ...run, findings: [{ index: 0, tag: "NONE", value: null, claim: "Nothing found.", sources: [], decision: "undecided" }], flags: [] };
    expect(html(<ResearchView run={none} busy={false} onDecide={noop} />)).not.toContain(">Accept<");
  });
  it("says the agent is off without a key and keeps replays available", () => {
    const off = html(<HealthContext.Provider value={{ health: { status: "ok", version: "x", database: "ok", ai_enabled: false }, offline: false, loading: false }}><ResearchPanel enquiryId={1} onChanged={noop} /></HealthContext.Provider>);
    expect(off).toContain("Disabled. No API key is set");
    expect(off).toContain("replay a saved example");
    expect(off).toContain("up to 5 searches");
    expect(off).toContain("no figure is ever changed by research");
    expect(off).toMatch(/<button class="btn"[^>]*disabled/);
  });
});
