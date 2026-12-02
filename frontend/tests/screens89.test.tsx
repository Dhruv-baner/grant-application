import { readFileSync } from "node:fs";
import path from "node:path";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { EvalsView } from "@/components/EvalsView";
import { HealthContext } from "@/components/Health";
import { ResearchPanel, ResearchView } from "@/components/ResearchPanel";
import { CompareTable, MatchBlock, NetherlandsChoice } from "@/components/SchemesPanel";
import type { EvalReport, ResearchRun, SchemeMatches, SchemesList } from "@/lib/types";

const fixture = <T,>(n: string): T => JSON.parse(readFileSync(path.join(__dirname, "fixtures", `${n}.json`), "utf8"));
const report: EvalReport = JSON.parse(readFileSync(path.join(__dirname, "../../backend/fixtures/evals/report.json"), "utf8"));
const run = fixture<ResearchRun>("research_run");
const match = fixture<SchemeMatches>("schemes_match");
const list = fixture<SchemesList>("schemes_list");
const html = (el: React.ReactElement) => renderToStaticMarkup(el);
const noop = () => {};

describe("the evals page", () => {
  it("shows the saved baseline honestly, and says the AI has not been run", () => {
    const out = html(<EvalsView report={report} onRerun={noop} rerunning={false} />);
    expect(out).toContain("Read this first");
    expect(out).toContain("not by a consultant");
    expect(out).toContain(`${report.rules.correct} of ${report.rules.n}`);
    expect(out).toContain("The AI check has not been run on this set yet");
    expect(out).toContain("make evals-ai");
    expect(out).toContain("Routine called R&amp;D");
    expect(out).toContain(`${report.faithfulness.passed} of ${report.faithfulness.checked}`);
    expect(out).toContain(`${report.robustness.passed} of ${report.robustness.checked}`);
  });
  it("lists every case with its label and the reason for it, and marks wrong answers in words", () => {
    const out = html(<EvalsView report={report} onRerun={noop} rerunning={false} />);
    for (const r of report.rows) expect(out).toContain(r.id);
    expect(out).toContain("Routine work in R&amp;D words");
    expect((out.match(/>wrong</g) ?? []).length).toBe(report.rows.filter((r) => r.rules !== r.truth).length);
  });
  it("shows the AI, the three ways of combining and the model choice when they exist", () => {
    const s = { ...report.rules, correct: 26, accuracy: 26 / 28, false_green: 0, false_red: 1, discarded: 2, errors: [] };
    const withAi: EvalReport = {
      ...report, ai: { models: { "cheap-model": { ...s, correct: 24, accuracy: 24 / 28 }, "strong-model": s }, primary: "strong-model" },
      policies: { "strong-model": {
        rules_only: { accuracy: 0.43, correct: 12, n: 28, false_green: 3, false_red: 0 },
        ai_prevails: { accuracy: 0.93, correct: 26, n: 28, false_green: 0, false_red: 1 },
        more_cautious: { accuracy: 0.6, correct: 17, n: 28, false_green: 0, false_red: 1 } } },
      policy_choice: "ai_prevails", routing: { model: "cheap-model", accuracy: 24 / 28, best_accuracy: 26 / 28, tolerance: 0.05 },
      rows: report.rows.map((r) => ({ ...r, ai: { "cheap-model": r.truth, "strong-model": r.truth } })),
    };
    const out = html(<EvalsView report={withAi} onRerun={noop} rerunning={false} />);
    expect(out).toContain("AI check, strong-model");
    expect(out).toContain("2 answers discarded by the safety checks");
    expect(out).toContain("AI prevails when its quotes check out");
    expect(out).toContain("Best on this set");
    expect(out).toContain("Cheapest model that is good enough");
    expect(out).toContain("cheap-model");
    expect(out).not.toContain("has not been run on this set yet");
  });
  it("can be told the check is running", () => {
    expect(html(<EvalsView report={report} onRerun={noop} rerunning />)).toContain("Running…");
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
    expect(off).toContain("Off. No API key is set");
    expect(off).toContain("replay a saved example");
    expect(off).toContain("up to 5 searches");
    expect(off).toContain("no figure is ever changed by research");
    expect(off).toMatch(/<button class="btn"[^>]*disabled/);
  });
});
