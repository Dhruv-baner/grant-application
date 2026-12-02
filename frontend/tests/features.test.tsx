import { readFileSync } from "node:fs";
import path from "node:path";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";
import { StackedBar, BarRows } from "@/components/Bars";
import { CompareView } from "@/components/CompareView";
import { CreditHero } from "@/components/CreditHero";
import { DocumentIntake, SuggestionRow } from "@/components/DocumentIntake";
import { EvalsView } from "@/components/EvalsView";
import { HealthContext } from "@/components/Health";
import { AiPanel } from "@/components/AiPanel";
import { Pipeline } from "@/components/Pipeline";
import { QueueList } from "@/components/QueueList";
import { ReadyLine } from "@/components/ReadyLine";
import { ReviewDocument } from "@/components/ReviewDocument";
import { EligibilityPanel, HistoryPanel, NotesChecklist } from "@/components/ReviewRail";
import { UsefulMarks } from "@/components/UsefulMarks";
import { WhatIfPanel } from "@/components/WhatIf";
import { api } from "@/lib/api";
import { changeShare, diffWords } from "@/lib/diff";
import { evidenceFrom } from "@/lib/evidence";
import { emptyForm } from "@/lib/form";
import { locate, segments } from "@/lib/highlight";
import { leftToDo, readiness } from "@/lib/ready";
import { applySuggestion, currentValue, isKnownField } from "@/lib/suggest";
import { isChanged, startingPoint, whatIfBody } from "@/lib/whatif";
import type { AiReview, EnquiryDetail, EnquirySummary, EvalReport, FeedbackSummary, SuggestResult, Suggestion } from "@/lib/types";

const fx = <T,>(n: string): T => JSON.parse(readFileSync(path.join(__dirname, "fixtures", `${n}.json`), "utf8"));
const muster = fx<EnquiryDetail>("musterfeld");
const website = fx<EnquiryDetail>("website");
const review = fx<AiReview>("musterfeld_ai_review");
const queue = fx<EnquirySummary[]>("queue");
const suggest = fx<SuggestResult>("suggest_result");
const summary = fx<FeedbackSummary>("feedback_summary");
const report: EvalReport = JSON.parse(readFileSync(path.join(__dirname, "../../backend/fixtures/evals/report.json"), "utf8"));
const html = (el: React.ReactElement) => renderToStaticMarkup(el);
const noop = () => {};
const doc = (extra: Partial<React.ComponentProps<typeof ReviewDocument>> = {}) =>
  html(<ReviewDocument draft={muster.draft} editable={false} onSaveTitle={async () => {}} onSaveSection={async () => {}} {...extra} />);
const withAi = (on: boolean, el: React.ReactElement) => (
  <HealthContext.Provider value={{ health: { status: "ok", version: "x", database: "ok", ai_enabled: on }, offline: false, loading: false }}>{el}</HealthContext.Provider>
);

// ---- finding a passage ----------------------------------------------------------------------------------
describe("locating a quoted passage", () => {
  const text = "Nobody knows yet whether the early   signal of damage\ncan be told apart.";
  it("ignores case and runs of spaces and returns the real range", () => {
    const r = locate(text, "nobody knows YET whether the early signal of damage");
    expect(r && text.slice(r.start, r.end)).toBe("Nobody knows yet whether the early   signal of damage");
  });
  it("matches a clipped quote as a prefix and ignores quote marks", () => {
    expect(locate(text, "\u201cNobody knows yet whether the early\u2026")).not.toBeNull();
  });
  it("finds nothing for text that is not there, or too little to mean anything", () => {
    expect(locate(text, "Everybody knows already")).toBeNull();
    expect(locate(text, "Nobody")).toBeNull();
    expect(locate("", "Nobody knows yet whether")).toBeNull();
  });
  it("splits text into plain, evidence and placeholder pieces, and a placeholder wins an overlap", () => {
    const t = "We test it on a rig. Part of the work is outsourced. [Consultant to confirm: the name] Then we stop.";
    const kinds = segments(t, ["Part of the work is outsourced. [Consultant to confirm: the name]"]).map((s) => s.kind);
    expect(kinds).toEqual(["plain", "evidence", "placeholder", "plain"]);
    expect(segments(t, []).map((s) => s.text).join("")).toBe(t);
    expect(segments("", ["anything long enough"])).toEqual([]);
  });
});

// ---- the document with its margin -----------------------------------------------------------------------------
describe("the annotated document", () => {
  const evidence = evidenceFrom(review.final.final);
  const critic = review.critic!.points;

  it("highlights each passage the R&D check used, in the draft itself", () => {
    const out = doc({ evidence });
    expect(out).toContain("<mark>This is not known to be possible today.</mark>");
    expect(out).toContain("<mark>Three signal-processing methods are being tested on a test rig.</mark>");
  });
  it("puts a note in the margin of the passage that was used, naming the criterion", () => {
    const out = doc({ evidence });
    const at = out.indexOf("<mark>This is not known to be possible today.</mark>");
    const status = review.final.final.criteria.find((c) => c.id === "new_knowledge")!.status === "covered" ? "covered" : "hinted at";
    const note = out.indexOf(`for new knowledge, ${status}.`, at);
    expect(note).toBeGreaterThan(at);
    expect(out.indexOf("Statement of technical uncertainty")).toBeLessThan(at);
  });
  it("puts a reviewer's comment beside the passage it quotes, not at the end of the section", () => {
    const out = doc({ critic });
    const para = out.indexOf("A university lab runs part of the signal-processing research.");
    const comment = out.indexOf(critic[1].comment);
    expect(para).toBeGreaterThan(0);
    expect(comment).toBeGreaterThan(para);
    expect(out.indexOf("Part of the work is carried out by an external contractor", para)).toBeGreaterThan(comment - 1);
  });
  it("shows a comment whose quote is not in the draft at the top of its section instead of dropping it", () => {
    const stray = [{ ...critic[0], quote: "This sentence is nowhere in the draft at all", comment: "A stray comment." }];
    const out = doc({ critic: stray });
    expect(out).toContain("A stray comment.");
    expect(out.indexOf("A stray comment.")).toBeLessThan(out.indexOf("Nobody knows yet whether"));
  });
  it("flags an open placeholder in the margin", () => {
    expect(doc()).toMatch(/To confirm<\/strong> contractor name, what they do/);
  });
  it("offers useful marks on reviewer notes only when it is given somewhere to send them", () => {
    expect(doc({ critic })).not.toContain("Useful?");
    const out = doc({ critic, votes: { "reviewer_point:0": true }, onVote: noop });
    expect(out).toContain("Useful?");
    expect(out).toMatch(/aria-pressed="true"[^>]*>Yes/);
  });
  it("sets the draft in a serif and the notes in a sans", () => {
    const out = doc({ critic });
    expect(out).toMatch(/<h2 class="font-serif[^>]*>(<span>)?Battery-powered/);
    expect(out).toMatch(/<p class="whitespace-pre-line font-serif text-base">/);
    expect(out).toMatch(/<div class="space-y-2 font-sans text-xs text-muted">/);
  });
  it("does not highlight anything that was not evidence", () => {
    expect(doc()).not.toContain("<mark>");
  });
  it("keeps every passage even with no notes at all", () => {
    const out = doc();
    for (const t of ["Edited by a consultant.", "Nobody knows yet whether", "Three signal-processing methods"]) expect(out).toContain(t);
  });
  it("highlights nothing in a German draft whose words differ from the English quotes", () => {
    expect(html(<ReviewDocument draft={fx<EnquiryDetail>("musterfeld_german").draft} editable={false} evidence={evidence} onSaveTitle={async () => {}} onSaveSection={async () => {}} />)).not.toContain("<mark>");
  });
});

describe("useful marks", () => {
  it("shows which answer is chosen and lets the same one be taken back", () => {
    const yes = html(<UsefulMarks markKey="question:0" votes={{ "question:0": true }} onVote={noop} />);
    expect(yes).toMatch(/aria-pressed="true"[^>]*>Yes<\/button>/);
    expect(yes).toMatch(/aria-pressed="false"[^>]*>No<\/button>/);
    const none = html(<UsefulMarks markKey="question:0" votes={{}} onVote={noop} question="Was this useful?" />);
    expect(none).not.toContain('aria-pressed="true"');
    expect(none).toContain("Was this useful?");
  });
});

// ---- the big number and the charts ------------------------------------------------------------------------------
describe("the credit figure", () => {
  it("is large, in money colour, and says where it comes from", () => {
    const out = html(<CreditHero cost={muster.cost} />);
    expect(out).toMatch(/class="num font-serif text-hero font-medium text-accent">€117,250</);
    expect(out).toContain("€335,000.00");
    for (const w of ["Personnel", "Contractors, 70% counted", "Depreciation"]) expect(out).toContain(w);
    expect(out).toContain("€280,000");
    expect(out).toContain("84%");              // 280,000 of 335,000
    expect(out).toContain("Counted as an SME");
    expect(out).toContain('role="img"');
  });
  it("says the years for a multi-year claim and the cap when it applied", () => {
    const multi = fx<EnquiryDetail>("recycling").cost;
    expect(html(<CreditHero cost={multi} />)).toContain("2025 to 2026");
    const capped = { ...muster.cost, years: muster.cost.years.map((y) => ({ ...y, cap_applied: true })) };
    expect(html(<CreditHero cost={capped} />)).toContain("reached the yearly limit");
  });
});

describe("the bars", () => {
  it("size each part by its share of the whole, and the parts fill the bar", () => {
    const out = html(<StackedBar label="x" parts={[{ label: "a", value: 1, tone: "accent" }, { label: "b", value: 3, tone: "ink" }]} />);
    expect(out).toMatch(/width="25"[^>]*fill-accent/);
    expect(out).toMatch(/x="25" y="0" width="75"[^>]*fill-ink/);
  });
  it("draw an empty track, not a broken bar, when there is nothing to show", () => {
    const out = html(<StackedBar label="x" parts={[{ label: "a", value: 0, tone: "accent" }]} />);
    expect(out).not.toContain("fill-accent");
  });
  it("cap a row at the full width and write the figure beside it", () => {
    const out = html(<BarRows caption="c" rows={[{ label: "Over", value: 9, max: 3, tone: "bad", text: "9" }, { label: "Half", value: 1, max: 2, tone: "muted", text: "1", note: "n" }]} />);
    expect(out).toMatch(/width="100"[^>]*fill-bad/);
    expect(out).toMatch(/width="50"[^>]*fill-muted/);
    expect(out).toContain(">9<");
  });
});

describe("the pipeline", () => {
  it("adds up the credit and says what holds the work up", () => {
    const out = html(<Pipeline rows={queue} />);
    const total = queue.reduce((n, r) => n + Number(r.total_credit), 0);
    expect(out).toContain(`€${total.toLocaleString("en-GB")}`);
    expect(out).toContain(`across ${queue.length} enquiries`);
    expect(out).toContain("Holding things up");
    expect(out).toMatch(/\d+ not yet reviewed/);
  });
  it("says so when nothing is in the way", () => {
    const done = queue.map((r) => ({ ...r, status: "sent" as const, placeholders: 0, warnings: 0 }));
    expect(html(<Pipeline rows={done} />)).toContain("Nothing is holding anything up.");
  });
  it("uses the singular for one enquiry", () => {
    expect(html(<Pipeline rows={[queue[0]]} />)).toContain("across 1 enquiry");
  });
});

describe("what is left, in the queue and on the page", () => {
  const row = (o: Partial<EnquirySummary>) => ({ ...queue[0], ...o });
  it("summarises one enquiry in a few words", () => {
    expect(leftToDo(row({ status: "drafted", placeholders: 1, warnings: 0 }))).toBe("1 placeholder, not yet reviewed");
    expect(leftToDo(row({ status: "drafted", placeholders: 2, warnings: 1 }))).toBe("2 placeholders, 1 warning to read, not yet reviewed");
    expect(leftToDo(row({ status: "reviewed", placeholders: 0, warnings: 0 }))).toBe("Ready to send");
    expect(leftToDo(row({ status: "sent" }))).toBe("Sent");
  });
  it("shows it under every company in the queue", () => {
    expect(html(<QueueList rows={queue} />)).toContain(leftToDo(queue[0]));
  });
  it("counts what stands between the draft and sending", () => {
    expect(readiness(muster.draft, "drafted", 4, 1).sentence).toBe("3 things left: 1 placeholder, 3 checks to tick, not yet reviewed.");
    expect(readiness(muster.draft, "drafted", 0, 0).sentence).toBe("2 things left: 1 placeholder, not yet reviewed.");
    expect(readiness({ ...muster.draft, sections: muster.draft.sections.map((s) => ({ ...s, placeholders: [] })) }, "reviewed", 2, 2))
      .toEqual({ items: [], ready: true, sentence: "Ready to send. Nothing is left to do." });
    expect(readiness(muster.draft, "sent", 9, 0).sentence).toBe("Sent. Nothing is left to do.");
  });
  it("uses the singular and never goes negative", () => {
    expect(readiness({ ...muster.draft, sections: muster.draft.sections.map((s) => ({ ...s, placeholders: [] })) }, "reviewed", 1, 0).sentence).toBe("1 thing left: 1 check to tick.");
    expect(readiness(muster.draft, "reviewed", 1, 5).items).toEqual(["1 placeholder"]);
  });
  it("renders the sentence", () => {
    expect(html(<ReadyLine draft={muster.draft} status="drafted" checksTotal={2} checksDone={0} />)).toContain("3 things left");
  });
  it("shows the ticks it is given", () => {
    const notes = muster.draft.notes;
    const checks = notes.filter((n) => n.severity === "check");
    const out = html(<NotesChecklist notes={notes} done={[checks[0].text]} onToggle={noop} />);
    expect(out).toContain(`1 of ${checks.length} checked`);
    expect(out).toContain("line-through");
  });
});

// ---- what if --------------------------------------------------------------------------------------------------------
describe("what if", () => {
  it("starts from the saved figures of the latest year", () => {
    expect(startingPoint(muster.intake)).toEqual({ personnel: "280000", contractors: "50000", depreciation: "20000", employees: "85", revenue: "14000000" });
  });
  it("builds a calculation with only the changed figures different", () => {
    const w = { ...startingPoint(muster.intake), contractors: "100000", employees: "260" };
    const made = whatIfBody(muster.intake, w) as { body: { company: { employees: number }; years: { contractors: string }[] } };
    expect(made.body.company.employees).toBe(260);
    expect(made.body.years[0].contractors).toBe("100000");
    expect(made.body.years[0]).toMatchObject({ personnel: "280000", depreciation: "20000" });
  });
  it("changes only the latest year of a multi-year claim", () => {
    const multi = fx<EnquiryDetail>("recycling").intake;
    const made = whatIfBody(multi, { ...startingPoint(multi), personnel: "1" }) as { body: { years: { year: number; personnel: string }[] } };
    expect(made.body.years.map((y) => y.personnel)).toEqual([multi.years[0].personnel, "1"]);
  });
  it.each([["personnel", "abc"], ["contractors", "1.234"], ["revenue", "-5"], ["employees", "0"], ["employees", "many"], ["personnel", ""]])(
    "refuses %s = %j with a plain reason", (key, value) => {
      const made = whatIfBody(muster.intake, { ...startingPoint(muster.intake), [key]: value });
      expect(made).toHaveProperty("error");
    });
  it("knows when nothing was changed", () => {
    const s = startingPoint(muster.intake);
    expect(isChanged(s, { ...s })).toBe(false);
    expect(isChanged(s, { ...s, personnel: "1" })).toBe(true);
    expect(isChanged(s, { ...s, personnel: " 280000 " })).toBe(false);
  });
  it("renders closed, with the saved figure to compare against", () => {
    const out = html(<WhatIfPanel intake={muster.intake} saved={muster.cost} />);
    expect(out).toContain("What if the numbers change?");
    expect(out).toContain("Nothing is saved");
    expect(out).toContain('value="280000"');
  });
});

// ---- comparing versions --------------------------------------------------------------------------------------------
describe("word comparison", () => {
  it("marks what was added and what was removed, and keeps the rest", () => {
    expect(diffWords("the sensor warns early", "the sensor warns very early on")).toEqual([
      { kind: "same", text: "the sensor warns" }, { kind: "add", text: "very" }, { kind: "same", text: "early" }, { kind: "add", text: "on" }]);
    expect(diffWords("a b c", "a c")).toEqual([{ kind: "same", text: "a" }, { kind: "del", text: "b" }, { kind: "same", text: "c" }]);
  });
  it("copes with empty sides and identical text", () => {
    expect(diffWords("", "")).toEqual([]);
    expect(diffWords("", "new text")).toEqual([{ kind: "add", text: "new text" }]);
    expect(diffWords("old text", "")).toEqual([{ kind: "del", text: "old text" }]);
    expect(changeShare(diffWords("same words here", "same   words\nhere"))).toBe(0);
  });
  it("measures how much changed", () => {
    expect(changeShare(diffWords("a b c d", "a b x d"))).toBeCloseTo(2 / 5);
  });
  it("does not freeze on very long texts", () => {
    const a = Array.from({ length: 3000 }, (_, i) => `w${i}`).join(" ");
    const b = Array.from({ length: 3000 }, (_, i) => `v${i}`).join(" ");
    const t = Date.now();
    expect(diffWords(a, b).map((o) => o.kind)).toEqual(["del", "add"]);
    expect(Date.now() - t).toBeLessThan(2000);
  });
  it("shows the two versions side by side with changes marked", () => {
    const b: EnquiryDetail = { ...muster, version: 3, draft: { ...muster.draft, sections: muster.draft.sections.map((s) => s.id === "summary" ? { ...s, text: "A completely rewritten summary of the project." } : s) } };
    const out = html(<CompareView a={muster} b={b} />);
    expect(out).toContain("<del");
    expect(out).toContain("<ins");
    expect(out).toContain("A completely rewritten summary");
    expect(out).toContain("No change");
    expect(out).toContain("The figures are the same in both");
    expect(out).toContain("Version 2");
    expect(out).toContain("Version 3");
  });
  it("says so when the figures differ", () => {
    const b = { ...muster, cost: { ...muster.cost, total_credit: "1.00" } };
    expect(html(<CompareView a={muster} b={b} />)).toContain("The figures differ");
  });
  it("links to a comparison from the history", () => {
    const versions = [{ version: 1, source: "template", note: null, created_at: "2026-12-02T10:00:00Z" }, { version: 2, source: "ai", note: "AI rewrite of version 1", created_at: "2026-12-02T10:05:00Z" }];
    expect(html(<HistoryPanel enquiryId={7} versions={versions} audit={[]} viewing={2} latest={2} onSelect={noop} />)).toContain('href="/enquiries/7/compare/1/2"');
    expect(html(<HistoryPanel enquiryId={7} versions={versions.slice(0, 1)} audit={[]} viewing={1} latest={1} onSelect={noop} />)).not.toContain("Compare versions");
  });
});

// ---- answering the AI's questions ---------------------------------------------------------------------------------------
describe("answering the AI's questions", () => {
  const props = { enquiryId: 1, version: 1, latest: 1, status: "drafted", language: "en" as const, review, votes: {}, onVote: noop, onChanged: noop };
  it("gives every question a box and a useful mark, and a button that says what it will do", () => {
    const out = withAi(true, <AiPanel {...props} />);
    const text = html(out);
    for (const q of review.questions) { expect(text).toContain(q); }
    expect((text.match(/<textarea/g) ?? []).length).toBe(review.questions.length);
    expect(text).toContain("Rewrite using my answers");
    expect(text).toMatch(/Rewrite using my answers<\/button>/);
    expect(text).toContain("Type what the client says");
    expect((text.match(/role="group"/g) ?? []).length).toBe(review.questions.length);
  });
  it("only shows the questions, with no boxes, on an older or German version", () => {
    for (const p of [{ version: 1, latest: 3 }, { language: "de" as const }, { status: "sent" }]) {
      const text = html(withAi(true, <AiPanel {...props} {...p} />));
      expect(text).not.toContain("<textarea");
      expect(text).toContain("Open the latest English version to answer these.");
    }
  });
  it("says the reviewer's points are in the margin", () => {
    expect(html(withAi(true, <AiPanel {...props} />))).toContain("shown in the margin beside the passages they refer to");
  });
  it("marks the final R&D answer as useful or not, once, without repeating the AI caveat", () => {
    const out = html(<EligibilityPanel elig={muster.eligibility} review={review} votes={{ "verdict:final": false }} onVote={noop} />);
    expect(out).toContain("Was this answer useful?");
    expect(out).toMatch(/aria-pressed="true"[^>]*>No</);
    expect((out.match(/AI assessment\./g) ?? []).length).toBe(1);
  });
});

// ---- reading a document ---------------------------------------------------------------------------------------------------
describe("applying a suggestion to the form", () => {
  const s = (field: string, value: string, quote = "q"): Suggestion => ({ field, label: field, value, quote });
  const base = emptyForm(2026);
  it("sets simple fields and replaces the name and title", () => {
    expect(applySuggestion(base, s("employees", "85")).employees).toBe("85");
    expect(applySuggestion(base, s("registered_in_germany", "yes")).registered_in_germany).toBe("yes");
    expect(applySuggestion({ ...base, company_name: "Old" }, s("company_name", "New GmbH")).company_name).toBe("New GmbH");
  });
  it("adds a text passage after what is there, and never twice", () => {
    const once = applySuggestion({ ...base, problem: "Already written." }, s("problem", "The client's words."));
    expect(once.problem).toBe("Already written.\n\nThe client's words.");
    expect(applySuggestion(once, s("problem", "The client's words.")).problem).toBe(once.problem);
    expect(applySuggestion(base, s("problem", "First.")).problem).toBe("First.");
  });
  it("puts a cost in the row for its year, reusing the empty first row", () => {
    const f = applySuggestion(base, s("year.2025.personnel", "280000"));
    expect(f.years).toHaveLength(1);
    expect(f.years[0]).toMatchObject({ year: "2025", personnel: "280000" });
    const g = applySuggestion(f, s("year.2025.contractors", "50000"));
    expect(g.years[0]).toMatchObject({ personnel: "280000", contractors: "50000" });
  });
  it("adds a row for a new year and fills an existing one in place", () => {
    const f = applySuggestion(applySuggestion(base, s("year.2025.personnel", "1")), s("year.2026.personnel", "2"));
    expect(f.years.map((y) => [y.year, y.personnel])).toEqual([["2025", "1"], ["2026", "2"]]);
    expect(applySuggestion(f, s("year.2026.personnel", "9")).years.map((y) => y.personnel)).toEqual(["1", "9"]);
  });
  it("leaves the form alone when there is no room for another year, and for unknown fields", () => {
    const full = { ...base, years: [2022, 2023, 2024, 2025, 2026].map((y) => ({ year: String(y), personnel: "1", contractors: "", depreciation: "" })) };
    expect(applySuggestion(full, s("year.2021.personnel", "5"))).toBe(full);
    expect(applySuggestion(base, s("ceo_name", "Anna"))).toBe(base);
  });
  it("does not change the form it was given", () => {
    const before = JSON.stringify(base);
    applySuggestion(base, s("year.2026.personnel", "5")); applySuggestion(base, s("problem", "x"));
    expect(JSON.stringify(base)).toBe(before);
  });
  it("shows what the form holds now, and knows the fields it can fill", () => {
    expect(currentValue({ ...base, employees: "12" }, s("employees", "85"))).toBe("12");
    expect(currentValue(applySuggestion(base, s("year.2026.personnel", "5")), s("year.2026.personnel", "9"))).toBe("5");
    expect(currentValue(base, s("year.2030.personnel", "9"))).toBe("");
    expect(["employees", "year.2026.depreciation", "problem", "company_name"].every(isKnownField)).toBe(true);
    expect(isKnownField("ceo_name")).toBe(false);
  });
  it("applies the whole real suggestion list from the backend to an empty form", () => {
    const f = suggest.suggestions.filter((x) => isKnownField(x.field)).reduce(applySuggestion, base);
    expect(f).toMatchObject({ company_name: "Musterfeld Sensorik GmbH", employees: "85", annual_revenue: "14000000", project_start_year: "2025", time_share_percent: "60" });
    expect(f.years[0]).toMatchObject({ year: "2026", personnel: "280000", contractors: "50000", depreciation: "20000" });
    expect(f.problem).toContain("warns of bearing damage");
  });
});

describe("the document panel", () => {
  const sug = suggest.suggestions.find((x) => x.field === "employees")!;
  it("shows each suggestion with the words it came from and a choice", () => {
    const out = html(<SuggestionRow s={sug} form={emptyForm(2026)} onAccept={noop} onSkip={noop} />);
    expect(out).toContain("Employees");
    expect(out).toContain("&quot;We have 85 employees&quot;");
    expect(out).toContain(">Use this<");
    expect(out).toContain(">Skip<");
  });
  it("says what would be replaced, and when it is already there", () => {
    expect(html(<SuggestionRow s={sug} form={{ ...emptyForm(2026), employees: "12" }} onAccept={noop} onSkip={noop} />)).toContain("This would replace it.");
    expect(html(<SuggestionRow s={sug} form={{ ...emptyForm(2026), employees: "85" }} onAccept={noop} onSkip={noop} />)).toContain("Already there");
    const prose = suggest.suggestions.find((x) => x.field === "problem")!;
    expect(html(<SuggestionRow s={prose} form={{ ...emptyForm(2026), problem: "Something else." }} onAccept={noop} onSkip={noop} />)).toContain("This would be added after it.");
  });
  it("shows the outcome once chosen", () => {
    expect(html(<SuggestionRow s={sug} form={emptyForm(2026)} done="accepted" onAccept={noop} onSkip={noop} />)).toContain("Added to the form.");
    expect(html(<SuggestionRow s={sug} form={emptyForm(2026)} done="skipped" onAccept={noop} onSkip={noop} />)).toContain("Skipped.");
  });
  it("explains itself, and is off without a key", () => {
    const out = html(withAi(false, <DocumentIntake form={emptyForm(2026)} onApply={noop} />));
    expect(out).toContain("Start from a document");
    expect(out).toContain("Nothing is filled in until you accept it");
    expect(out).toContain("Disabled. No API key is set");
    expect(out).toMatch(/<button[^>]*disabled=""[^>]*>Read it/);
    expect(out).toContain("Up to 4 MB");
  });
  it("is ready to use when the AI is on", () => {
    const out = html(withAi(true, <DocumentIntake form={emptyForm(2026)} onApply={noop} />));
    expect(out).not.toContain("Disabled. No API key");
    expect(out).toContain('accept=".pdf,.docx,.txt,.md,.eml"');
  });
});

// ---- the evals page -------------------------------------------------------------------------------------------------------
describe("the consultants' marks on the evals page", () => {
  const view = (feedback: FeedbackSummary | null) =>
    html(<EvalsView report={report} aiEnabled onRunAi={noop} runningAi={false} onRerun={noop} rerunning={false} feedback={feedback} />);
  it("shows what consultants marked useful, as a share of the marks", () => {
    const out = view(summary);
    expect(out).toContain("What consultants said was useful");
    expect(out).toContain("1 of 2");
    expect(out).toContain("Reviewer points");
    expect(out).toContain("3 marks so far");
  });
  it("leaves that section out until there is a mark", () => {
    expect(view({ targets: {}, total: 0 })).not.toContain("What consultants said");
    expect(view(null)).not.toContain("What consultants said");
  });
});

// ---- talking to the server ------------------------------------------------------------------------------------------------
describe("the new calls", () => {
  afterEach(() => vi.unstubAllGlobals());
  const ok = (body: unknown = {}) => vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => body });
  it("sends the client's answers with a rewrite, and none by default", async () => {
    const f = ok(); vi.stubGlobal("fetch", f);
    await api.aiRewrite(3, [{ question: "Q?", answer: "A." }]);
    await api.aiRewrite(3);
    expect(JSON.parse(f.mock.calls[0][1].body)).toEqual({ answers: [{ question: "Q?", answer: "A." }] });
    expect(JSON.parse(f.mock.calls[1][1].body)).toEqual({ answers: [] });
  });
  it("sends a mark, and takes one back with null", async () => {
    const f = ok({ votes: {} }); vi.stubGlobal("fetch", f);
    await api.vote(3, 2, "reviewer_point", "1", true);
    await api.vote(3, 2, "reviewer_point", "1", null);
    expect(f.mock.calls[0][1].method).toBe("PUT");
    expect(JSON.parse(f.mock.calls[0][1].body)).toEqual({ version: 2, target: "reviewer_point", ref: "1", useful: true });
    expect(JSON.parse(f.mock.calls[1][1].body).useful).toBeNull();
  });
  it("sends a file as the raw body with its name in the address", async () => {
    const f = ok({ suggestions: [] }); vi.stubGlobal("fetch", f);
    const file = new File(["hello"], "Client email (1).pdf", { type: "application/pdf" });
    await api.suggestFromFile(file);
    const [url, init] = f.mock.calls[0];
    expect(String(url)).toMatch(/\/api\/intake\/suggest-file\?filename=Client%20email%20\(1\)\.pdf$/);
    expect(init.body).toBe(file);
    expect(init.headers["Content-Type"]).toBe("application/octet-stream");
  });
  it("sends pasted text as JSON", async () => {
    const f = ok({ suggestions: [] }); vi.stubGlobal("fetch", f);
    await api.suggestFromText("An email.");
    expect(JSON.parse(f.mock.calls[0][1].body)).toEqual({ text: "An email." });
  });
  it("reads the marks for a version, or the latest", async () => {
    const f = ok({ votes: {} }); vi.stubGlobal("fetch", f);
    await api.feedback(4); await api.feedback(4, 2); await api.feedbackSummary();
    expect(f.mock.calls.map((c) => String(c[0]).replace(/^.*\/api/, "/api"))).toEqual(["/api/enquiries/4/feedback", "/api/enquiries/4/feedback?version=2", "/api/feedback/summary"]);
  });
});
