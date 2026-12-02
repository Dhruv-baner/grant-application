import { readFileSync } from "node:fs";
import path from "node:path";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { IntakeForm } from "@/components/IntakeForm";
import { LivePanel } from "@/components/LivePanel";
import { QueueList } from "@/components/QueueList";
import { ReviewDocument } from "@/components/ReviewDocument";
import { AiPanel } from "@/components/AiPanel";
import { HealthContext } from "@/components/Health";
import { EligibilityPanel, ExportPanel, HistoryPanel, NotesChecklist } from "@/components/ReviewRail";
import { StatusBar } from "@/components/StatusBar";
import { RatingBadge, StatusChip, VerdictChip } from "@/components/ui";
import { emptyForm } from "@/lib/form";
import { SAMPLES } from "@/lib/samples";
import type { AiReview, EnquiryDetail, EnquirySummary } from "@/lib/types";

const load = <T,>(n: string): T => JSON.parse(readFileSync(path.join(__dirname, "fixtures", `${n}.json`), "utf8"));
const muster = load<EnquiryDetail>("musterfeld");
const website = load<EnquiryDetail>("website");
const recycling = load<EnquiryDetail>("recycling");
const review = load<AiReview>("musterfeld_ai_review");
const german = load<EnquiryDetail>("musterfeld_german");
const noop = async () => {};
const withAi = (on: boolean, el: React.ReactElement) => (
  <HealthContext.Provider value={{ health: { status: "ok", version: "x", database: "ok", ai_enabled: on }, offline: false, loading: false }}>{el}</HealthContext.Provider>
);
const html = (el: React.ReactElement) => renderToStaticMarkup(el);

describe("queue", () => {
  const rows = load<EnquirySummary[]>("queue");
  it("shows every company with its status, check, quality and credit", () => {
    const out = html(<QueueList rows={rows} />);
    for (const r of rows) expect(out).toContain(r.company_name);
    expect(out).toContain("€117,250");
    expect(out).toContain("Likely R&amp;D");
    expect(out).toContain("Unlikely");
    expect(out).toContain('href="/enquiries/');
  });
});

describe("review document: the sample", () => {
  const out = html(<ReviewDocument draft={muster.draft} editable onSaveTitle={noop} onSaveSection={noop} />);
  it("shows the title, the four sections and the BSFZ pointer", () => {
    expect(out).toContain("Battery-powered early-warning sensor for pump bearing damage");
    for (const h of ["Project summary", "Statement of technical uncertainty", "Qualifying R&amp;D activities", "Estimated eligible costs"]) expect(out).toContain(h);
    expect(out).toContain("This is the part the BSFZ judges.");
  });
  it("shows the engine's numbers in the cost table", () => {
    expect(out).toContain("€335,000.00");
    expect(out).toContain("€117,250.00");
    expect(out).toContain("€35,000.00");
    expect(out).toContain("Credit at 35%");
  });
  it("highlights the open placeholder", () => {
    expect(out).toMatch(/<span class="[^"]*text-caution[^"]*">\[Consultant to confirm: contractor name/);
  });
  it("marks the edited section and offers edit buttons", () => {
    expect(out).toContain("edited by consultant");
    expect(out).toContain("Edited by a consultant.");
    expect((out.match(/>Edit</g) ?? []).length).toBe(4);   // title plus three sections, not the costs
  });
  it("hides every edit button when read-only", () => {
    expect(html(<ReviewDocument draft={muster.draft} editable={false} onSaveTitle={noop} onSaveSection={noop} />)).not.toContain(">Edit<");
  });
});

describe("review document: routine work and multi-year", () => {
  it("shows weak ratings for the website redesign", () => {
    const out = html(<ReviewDocument draft={website.draft} editable onSaveTitle={noop} onSaveSection={noop} />);
    expect(out).toContain("Weak");
    expect(out).toContain("Nothing new technically.");
  });
  it("lists both claim years", () => {
    const out = html(<ReviewDocument draft={recycling.draft} editable onSaveTitle={noop} onSaveSection={noop} />);
    expect(out).toContain(">2025<");
    expect(out).toContain(">2026<");
    expect(out).toContain("€160,475.00");
  });
});

describe("review rail", () => {
  it("shows the warning, the checks and the progress for the routine case", () => {
    const out = html(<NotesChecklist notes={website.draft.notes} done={[]} onToggle={noop} />);
    expect(out).toContain('role="note"');
    expect(out).toContain("0 of");
    expect(out).toContain('type="checkbox"');
    expect(out).toContain("Good to know");
  });
  it("shows evidence with the matched phrase marked", () => {
    const out = html(<EligibilityPanel elig={muster.eligibility} />);
    expect(out).toContain("<mark>");
    expect(out).toContain("Technical uncertainty");
    expect(out).toContain("Rule-based triage.");
  });
  it("quotes a sentence only once, even if two signals matched in it", () => {
    const out = html(<EligibilityPanel elig={muster.eligibility} />);
    const sentence = "Three signal-processing methods are being tested on a test rig.";
    expect(out.split("Three signal-processing methods are being tested on a ").length - 1).toBe(1);
    expect(out).toContain(sentence.slice(0, 20));
  });
  it("shows the routine wording and the questions for the redesign", () => {
    const out = html(<EligibilityPanel elig={website.eligibility} />);
    expect(out).toContain("Routine-work wording");
    expect(out).toContain("Ask the client:");
    expect(out).toContain("Ignored because the sentence says");
  });
  it("lists versions newest first and the audit trail", () => {
    const out = html(<HistoryPanel enquiryId={1} versions={load("musterfeld_versions")} audit={load("musterfeld_audit")} viewing={2} latest={2} onSelect={() => {}} />);
    expect(out.indexOf("Version 2")).toBeLessThan(out.indexOf("Version 1"));
    expect(out).toContain("Draft edited (version 2)");
    expect(out).toContain("Audit trail (");
  });
});

describe("AI panel", () => {
  const props = { enquiryId: 1, version: 1, latest: 1, status: "drafted", language: "en" as const, review: null, votes: {}, onVote: () => {}, onChanged: () => {} };
  it("says AI is off, names the setting, and disables every button, when there is no key", () => {
    const out = html(withAi(false, <AiPanel {...props} />));
    expect(out).toContain("Disabled. No API key is set");
    expect(out).toContain("ANTHROPIC_API_KEY");
    expect((out.match(/disabled=""/g) ?? []).length).toBe(3);
  });
  it("enables the three actions when AI is on and the latest English version is open", () => {
    const out = html(withAi(true, <AiPanel {...props} />));
    expect(out).not.toContain("disabled");
    for (const t of ["Check with AI", "Rewrite with AI", "Create German version"]) expect(out).toContain(t);
    expect(out).toContain("Saved as a new version");
  });
  it("only allows a check on an older version", () => {
    const out = html(withAi(true, <AiPanel {...props} version={1} latest={3} />));
    expect(out).toContain("Rewrite and translate only work on the latest version");
    expect((out.match(/disabled=""/g) ?? []).length).toBe(2);
  });
  it("blocks rewriting and translating the German version, and explains", () => {
    const out = html(withAi(true, <AiPanel {...props} language="de" />));
    expect(out).toContain("This is the German version");
    expect((out.match(/disabled=""/g) ?? []).length).toBe(2);
  });
  it("blocks writing once sent", () => {
    expect((html(withAi(true, <AiPanel {...props} status="sent" />)).match(/disabled=""/g) ?? []).length).toBe(2);
  });
  it("shows the result of a check: basis, questions, the reviewer, and any partial failure", () => {
    const withErrors = { ...review, errors: ["Reviewer: the AI took too long to answer."] };
    const out = html(withAi(true, <AiPanel {...props} review={withErrors} />));
    expect(out).toContain("Confirmed by rules and AI");
    expect(out).toContain("Questions to ask the client");
    expect(out).toContain("What detection accuracy would count as success?");
    expect(out).toContain("Sceptical reviewer");
    expect(out).toContain("2 points, shown in the margin beside the passages they refer to");
    expect(out).toContain("the AI took too long to answer");
    expect(out).toContain("Check again with AI");
  });
});

describe("one final R&D answer", () => {
  it("shows the combined answer, its basis and how it was reached", () => {
    const out = html(<EligibilityPanel elig={muster.eligibility} review={review} />);
    expect(out).toContain("Confirmed by rules and AI");
    expect(out).toContain("How we got here");
    expect(out).toContain("Rules said: Likely R&amp;D.");
    expect(out).toContain("AI said: Likely R&amp;D.");
    expect(out).toContain("AI assessment.");
    expect(out).toContain("<mark>");                                  // the AI's quotes are highlighted like the rules' evidence
  });
  it("shows an override with both verdicts", () => {
    const override = { ...review, final: { ...review.final, basis: "ai_override" as const, rules_verdict: "needs_info" as const,
      explanation: "The rules said needs more information, the AI said likely R&D." } };
    const out = html(<EligibilityPanel elig={muster.eligibility} review={override} />);
    expect(out).toContain("AI overrides the rules");
    expect(out).toContain("Rules said: Needs info.");
  });
  it("falls back to the rules, labelled as such, when the AI had no usable answer", () => {
    const fallback = { ...review, ai: null, final: { ...review.final, final: muster.eligibility, basis: "rules_only" as const, ai_verdict: null,
      explanation: "Rules only, not yet checked by AI." } };
    const out = html(<EligibilityPanel elig={muster.eligibility} review={fallback} />);
    expect(out).toContain("Rules only, not yet checked by AI");
    expect(out).toContain("AI: no usable answer.");
    expect(out).toContain("Rule-based triage.");
  });
  it("is unchanged when there is no AI check", () => {
    const out = html(<EligibilityPanel elig={muster.eligibility} review={null} />);
    expect(out).not.toContain("How we got here");
    expect(out).toContain("Rule-based triage.");
  });
});

describe("reviewer notes and the German version", () => {
  it("puts each reviewer point under its section", () => {
    const out = html(<ReviewDocument draft={muster.draft} critic={review.critic!.points} editable onSaveTitle={noop} onSaveSection={noop} />);
    expect(out).toContain("Reviewer, serious");
    expect(out).toContain("Say what detection rate or lead time would count as success.");
    expect(out).toContain("Name the lab and what it does.");
    expect(out.indexOf("Reviewer, serious")).toBeGreaterThan(out.indexOf("Statement of technical uncertainty"));
  });
  it("shows no reviewer notes when there is no check", () => {
    expect(html(<ReviewDocument draft={muster.draft} editable onSaveTitle={noop} onSaveSection={noop} />)).not.toContain("Reviewer");
  });
  it("renders the German draft with German headings, small labels, a warning and the back-translation", () => {
    const out = html(<ReviewDocument draft={german.draft} editable onSaveTitle={noop} onSaveSection={noop} />);
    expect(out).toContain('lang="de"');
    expect(out).toContain("Machine translation");
    expect(out).toContain("This German version was made by AI");
    for (const h of ["Projektzusammenfassung", "Technische Unsicherheit", "Qualifizierende F&amp;E-Tätigkeiten"]) expect(out).toContain(h);
    expect(out).toContain(">Offene technische Frage<");                 // styled as a label, like the English ones
    expect(out).toContain("335.000,00 EUR");
    expect(out).toContain("English back-translation, to check the German");
    expect(out).toContain("Nobody knows so far whether");
    expect(out).toContain("BSFZ-Antrag, erster Entwurf");
  });
  it("tells the consultant which mark a German file carries", () => {
    const out = html(<ExportPanel enquiryId={1} version={2} latest={2} status="drafted" openPlaceholders={0} language="de" />);
    expect(out).toContain("ENTWURF, maschinell übersetzt");
    expect(out).toContain("German file");
  });
  it("labels each kind of version in the history", () => {
    const versions = [
      { version: 1, source: "template", note: "First draft from template", created_at: "2026-12-02T10:00:00Z" },
      { version: 2, source: "ai", note: "AI rewrite of version 1", created_at: "2026-12-02T10:05:00Z" },
      { version: 3, source: "ai", note: "German translation of version 2", created_at: "2026-12-02T10:10:00Z" },
    ];
    const out = html(<HistoryPanel enquiryId={1} versions={versions} audit={[]} viewing={3} latest={3} onSelect={() => {}} />);
    expect(out).toContain("AI rewrite of version 1");
    expect(out).toContain("German translation of version 2");
  });
});

describe("the queue", () => {
  it("marks rows the AI has checked", () => {
    const out = html(<QueueList rows={load<EnquirySummary[]>("queue")} />);
    expect((out.match(/AI-checked/g) ?? []).length).toBe(1);
  });
});

describe("download panel", () => {
  it("links to Word and PDF for this exact version, clean by default", () => {
    const out = html(<ExportPanel enquiryId={7} version={2} latest={2} status="drafted" openPlaceholders={1} />);
    expect(out).toContain("/api/enquiries/7/export?format=docx&amp;version=2&amp;review_notes=false");
    expect(out).toContain("/api/enquiries/7/export?format=pdf&amp;version=2&amp;review_notes=false");
    expect(out).toContain("download");
    expect(out).not.toContain("checked");
  });
  it("warns about the DRAFT mark and open placeholders", () => {
    const out = html(<ExportPanel enquiryId={1} version={1} latest={1} status="drafted" openPlaceholders={2} />);
    expect(out).toContain("DRAFT, not yet reviewed");
    expect(out).toContain("2 placeholders are still open");
  });
  it("does not mention the DRAFT mark for a reviewed, latest version", () => {
    const out = html(<ExportPanel enquiryId={1} version={3} latest={3} status="reviewed" openPlaceholders={0} />);
    expect(out).not.toContain("DRAFT");
    expect(out).not.toContain("placeholder");
  });
  it("says an earlier version is always marked as draft", () => {
    const out = html(<ExportPanel enquiryId={1} version={1} latest={3} status="reviewed" openPlaceholders={0} />);
    expect(out).toContain("an earlier draft");
    expect(out).toContain("not the latest version");
  });
});

describe("status bar", () => {
  it("offers review on a drafted enquiry", () => {
    const out = html(<StatusBar enquiryId={1} status="drafted" draft={muster.draft} onChange={noop} />);
    expect(out).toContain("Mark as reviewed");
    expect(out).toContain("Edit intake");
  });
  it("offers reopen and send once reviewed", () => {
    const out = html(<StatusBar enquiryId={1} status="reviewed" draft={muster.draft} onChange={noop} />);
    expect(out).toContain("Reopen");
    expect(out).toContain("Mark as sent");
  });
  it("is locked once sent", () => {
    const out = html(<StatusBar enquiryId={1} status="sent" draft={muster.draft} onChange={noop} />);
    expect(out).toContain("locked");
    expect(out).not.toContain("Edit intake");
  });
});

describe("intake form", () => {
  it("renders every section and field, empty", () => {
    const out = html(<IntakeForm initial={emptyForm(2026)} currentYear={2026} submitLabel="Create draft" showSamples onSubmit={noop} />);
    for (const s of ["Company", "The project", "Team", "Costs by year"]) expect(out).toContain(s);
    for (const l of ["Company name", "Employees", "Annual revenue (EUR)", "What is technically uncertain?", "Personnel (EUR)"]) expect(out).toContain(l);
    expect(out).toContain("Create draft");
    expect(out).toContain("Sample from the brief (R&amp;D)");
  });
  it("shows the year choices for this year and four earlier", () => {
    const out = html(<IntakeForm initial={emptyForm(2026)} currentYear={2026} submitLabel="x" onSubmit={noop} />);
    for (const y of [2022, 2023, 2024, 2025, 2026]) expect(out).toContain(`value="${y}"`);
    expect(out).not.toContain('value="2021"');
  });
  it("fills in from a sample and hides the sample buttons when editing", () => {
    const out = html(<IntakeForm initial={SAMPLES[0].form(2026)} currentYear={2026} submitLabel="Save" onSubmit={noop} />);
    expect(out).toContain("Musterfeld Sensorik GmbH");
    expect(out).not.toContain("Try it with:");
  });
});

describe("live panel", () => {
  it("starts with plain guidance, not blanks", () => {
    const out = html(<LivePanel form={emptyForm(2026)} />);
    expect(out).toContain("Enter employees, revenue and one year of costs");
    expect(out).toContain("Describe the project");
  });
});

describe("chips", () => {
  it("pair a word with every colour", () => {
    expect(html(<RatingBadge level="needs_review" />)).toContain("Needs review");
    expect(html(<VerdictChip verdict="not_eligible" />)).toContain("Not eligible");
    expect(html(<StatusChip status="sent" />)).toContain("Sent");
  });
});
