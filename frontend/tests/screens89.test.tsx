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
  it("leads with the cases nothing was tuned on, and says in plain words what the columns mean", () => {
    const out = view();
    expect(out).toContain("Read this first");
    expect(out).toContain("not by a consultant");
    expect(out).toContain(`Measured on ${frozen.n} cases nothing was tuned on`);
    expect(out).toContain(`${frozen.correct} of ${frozen.n}`);
    expect(out).toContain("needs more information");
    expect(out).toContain("Routine called R&amp;D");
    expect(out).toContain("is counted as not right, but it is a safe answer");
    expect(out).toContain("a gap of two or three cases is noise");
  });
  it("writes a sentence that adds up, so the numbers cannot be misread", () => {
    const b = frozen.buckets;
    expect(b.right + b.needs_info + b.off + b.costly_green + b.costly_red).toBe(frozen.n);
    const out = view();
    expect(out).toContain(`made <span class="num font-medium">${b.costly_green + b.costly_red}</span> costly mistakes`);
    expect(out).toContain("never approved routine work or dismissed real R&amp;D");
  });
  it("explains why three groups, with the development and frozen numbers side by side", () => {
    const out = view();
    expect(out).toContain("Why three groups of cases?");
    expect(out).toContain("Development, 17 cases");
    expect(out).toContain("Test, seen early, 11 cases");
    expect(out).toContain("Frozen, 30 cases");
    expect(out).toContain("what that flattery looks like");
    expect(report.splits.rules.dev.accuracy).toBeGreaterThan(frozen.accuracy);
  });
  it("offers a button where it used to say to run a command", () => {
    const out = view();
    expect(out).toContain("The AI has not been measured on these cases yet");
    expect(out).toContain("Measure the AI on these 30 cases");
    expect(out).toContain(`Measure all ${report.n_cases} cases instead`);
    expect(out).toContain("one AI call per case");
    expect(out).not.toContain("make evals-ai");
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
  it("shows the AI beside the rules once it has been measured, with the same columns", () => {
    const out = view({ aiRun });
    const a = aiRun.report.splits.ai!.frozen;
    expect(out).toContain(`AI, ${aiRun.model}`);
    expect(out).toContain(`${a.correct} of ${a.n}`);
    expect(out).toContain("Rules and AI together");
    expect(out).toContain("Measure the AI again");
    expect(out).not.toContain("has not been measured on these cases yet");
    expect(out).toContain(`with ${aiRun.model} on the ${aiRun.report.n_cases} frozen cases`);
    expect(a.false_green + a.false_red).toBe(2);                           // the fake judge was given one costly mistake of each kind
  });
  it("draws the results as bars, with the AI only when it exists", () => {
    const plain = view();
    expect(plain).toContain("How often each method is right");
    expect(plain).toContain("The mistakes that cost something");
    expect(plain).toContain(`${Math.round(frozen.accuracy * 100)}%`);
    expect(plain).not.toContain("AI, routine called R&amp;D");
    expect(view({ aiRun })).toContain("AI, routine called R&amp;D");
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
    expect(out).toMatch(/<details><summary[^>]*>Every case, 58 in all<\/summary>/);
    expect((out.match(/<details/g) ?? []).length).toBeGreaterThan(report.n_cases);          // one for the list and one for every case
    expect(out).not.toMatch(/<details[^>]* open/);
    for (const r of report.rows) expect(out).toContain(r.id);
  });
  it("shows inside a case what the client wrote and why it has its label", () => {
    const r = report.rows.find((x) => x.id === "f-20")!;
    const out = view();
    expect(out).toContain("Why this label");
    expect(out).toContain(r.why);
    expect(out).toContain(r.request.uncertainty);
    expect(out).toContain("Routine work in R&amp;D words");
  });
  it("marks a wrong answer in words and colour, for the rules and for the AI", () => {
    const wrongRules = report.rows.filter((r) => r.rules !== r.truth).length;
    expect((view().match(/font-medium text-bad/g) ?? []).length).toBeGreaterThanOrEqual(wrongRules);
    const wrongAi = aiRun.report.rows.filter((r) => r.ai[aiRun.model] !== r.truth).length;
    expect(wrongAi).toBe(3);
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
