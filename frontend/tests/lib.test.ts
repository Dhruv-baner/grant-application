import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { exportUrl } from "@/lib/api";
import { auditLabel } from "@/lib/audit";
import { countOpenPlaceholders } from "@/lib/draft";
import { parseDetail } from "@/lib/errors";
import { emptyForm, formFromIntake, liveBodies, parseMoney, toIntake } from "@/lib/form";
import { eur, eur0, pct, splitAround, splitLabel, splitPlaceholders } from "@/lib/format";
import { SAMPLES } from "@/lib/samples";
import type { AuditEvent } from "@/lib/types";

const YEAR = 2026;
const fixture = (n: string) => JSON.parse(readFileSync(path.join(__dirname, "fixtures", `${n}.json`), "utf8"));
const backendIntake = (n: string) =>
  JSON.parse(readFileSync(path.join(__dirname, "../../backend/fixtures/intakes", `${n}.json`), "utf8")).intake;

describe("parseMoney", () => {
  it.each([
    ["280000", "280000"], ["280,000", "280000"], ["280 000", "280000"], ["280000.5", "280000.5"], ["0", "0"],
  ])("accepts %s", (raw, want) => expect(parseMoney(raw)).toBe(want));
  it("treats blank as null", () => { expect(parseMoney("")).toBeNull(); expect(parseMoney("   ")).toBeNull(); });
  it.each(["abc", "1.234", "-5", "NaN", "1e5", "€100", "12.", "1,2,3.456"])("rejects %s", (raw) => expect(parseMoney(raw)).toBeUndefined());
});

describe("toIntake", () => {
  it("builds the backend's intake from the Musterfeld sample, exactly", () => {
    const r = toIntake(SAMPLES[0].form(YEAR), YEAR);
    expect(r.ok).toBe(true);
    if (r.ok) expect(r.intake).toEqual(backendIntake("musterfeld"));
  });
  it("builds the backend's intake from the website sample, exactly", () => {
    const r = toIntake(SAMPLES[1].form(YEAR), YEAR);
    expect(r.ok).toBe(true);
    if (r.ok) expect(r.intake).toEqual({ ...backendIntake("website_redesign"), project_start_year: YEAR });
  });
  it("lists what is missing on an empty form", () => {
    const r = toIntake(emptyForm(YEAR), YEAR);
    expect(r.ok).toBe(false);
    if (!r.ok) expect(Object.keys(r.errors)).toEqual(["company_name", "employees", "annual_revenue", "years.0.personnel"]);
  });
  it("catches bad numbers and ranges", () => {
    const f = { ...SAMPLES[0].form(YEAR), employees: "0", time_share_percent: "101", project_start_year: "3000", team_headcount: "0" };
    const r = toIntake(f, YEAR);
    expect(r.ok).toBe(false);
    if (!r.ok) expect(Object.keys(r.errors).sort()).toEqual(["employees", "project_start_year", "team_headcount", "time_share_percent"]);
  });
  it("catches a duplicate year and a bad amount", () => {
    const f = SAMPLES[0].form(YEAR);
    f.years = [f.years[0], { ...f.years[0], personnel: "12.345" }];
    const r = toIntake(f, YEAR);
    expect(r.ok).toBe(false);
    if (!r.ok) expect(r.errors["years.1.year"]).toMatch(/twice/), expect(r.errors["years.1.personnel"]).toMatch(/digits/);
  });
  it("rejects text over the limit", () => {
    const r = toIntake({ ...SAMPLES[0].form(YEAR), problem: "x".repeat(5001) }, YEAR);
    expect(r.ok).toBe(false);
  });
  it("accepts a zero-cost row only when personnel is entered", () => {
    const f = SAMPLES[0].form(YEAR); f.years[0].personnel = "0";
    expect(toIntake(f, YEAR).ok).toBe(true);
  });
  it("round-trips an intake through the form", () => {
    const intake = backendIntake("recycling_de");
    const r = toIntake(formFromIntake(intake), YEAR);
    expect(r.ok).toBe(true);
    if (r.ok) expect(r.intake).toEqual(intake);
  });
  it("sends blanks as null and a missing contractor figure as 0", () => {
    const f = SAMPLES[0].form(YEAR);
    Object.assign(f, { project_title: "  ", project_start_year: "", team_headcount: "", time_share_percent: "", registered_in_germany: "unknown" });
    f.years[0].contractors = ""; f.years[0].depreciation = "";
    const r = toIntake(f, YEAR);
    expect(r.ok).toBe(true);
    if (r.ok) {
      expect(r.intake).toMatchObject({ project_title: null, project_start_year: null, team_headcount: null, time_share_percent: null, registered_in_germany: null });
      expect(r.intake.years[0]).toMatchObject({ contractors: "0", depreciation: "0" });
    }
  });
});

describe("liveBodies", () => {
  it("has no calculation until the numbers are complete, but always has an eligibility body", () => {
    const b = liveBodies(emptyForm(YEAR));
    expect(b.calc).toBeNull();
    expect(b.eligibility).toBeTruthy();
  });
  it("builds a calculation request from the sample", () => {
    const b = liveBodies(SAMPLES[0].form(YEAR));
    expect(b.calc).toEqual({
      company: { employees: 85, annual_revenue: "14000000" },
      years: [{ year: 2026, personnel: "280000", contractors: "50000", depreciation: "20000" }],
      project_start_year: 2025, team_headcount: 4, time_share_percent: "60",
    });
  });
  it("skips half-typed rows instead of failing", () => {
    const f = SAMPLES[0].form(YEAR);
    f.years.push({ year: "2025", personnel: "12x", contractors: "", depreciation: "" });
    expect((liveBodies(f).calc as { years: unknown[] }).years).toHaveLength(1);
  });
  it("drops an out-of-range time share", () => {
    const f = SAMPLES[0].form(YEAR); f.time_share_percent = "250";
    expect(liveBodies(f).calc).not.toHaveProperty("time_share_percent");
  });
});

describe("format", () => {
  it("formats euros", () => { expect(eur("335000.00")).toBe("€335,000.00"); expect(eur0("117250.00")).toBe("€117,250"); expect(eur("x")).toBe("n/a"); });
  it("formats rates", () => { expect(pct("0.35")).toBe("35%"); expect(pct("0.25")).toBe("25%"); });
  it("splits placeholders", () => {
    const parts = splitPlaceholders("Ask [Consultant to confirm: the name] today.");
    expect(parts.map((p) => p.hit)).toEqual([false, true, false]);
    expect(parts[1].text).toBe("[Consultant to confirm: the name]");
    expect(splitPlaceholders("plain")).toEqual([{ text: "plain", hit: false }]);
  });
  it("marks the matched phrase, ignoring case", () => {
    expect(splitAround("We run an Experiment today.", "experiment")).toEqual([
      { text: "We run an ", hit: false }, { text: "Experiment", hit: true }, { text: " today.", hit: false }]);
    expect(splitAround("nothing here", "zzz")).toEqual([{ text: "nothing here", hit: false }]);
    expect(splitAround("text", "")).toEqual([{ text: "text", hit: false }]);
  });
  it("splits a leading label", () => {
    expect(splitLabel("Open technical question: Nobody knows")).toEqual(["Open technical question:", "Nobody knows"]);
    expect(splitLabel("No label here")).toEqual([null, "No label here"]);
    expect(splitLabel("Offene technische Frage: Niemand weiß")).toEqual(["Offene technische Frage:", "Niemand weiß"]);
    expect(splitLabel("Neuheit: Ein Sensor")).toEqual(["Neuheit:", "Ein Sensor"]);
    expect(splitLabel("SME: 85 employees")).toEqual([null, "SME: 85 employees"]);          // not one of the template's labels
    expect(splitLabel("Total eligible costs: EUR 1")[0]).toBeNull();
    expect(splitLabel("Musterfeld GmbH (85 employees). About the company: x")[0]).toBeNull();
  });
});

describe("parseDetail", () => {
  it("passes plain messages through", () => expect(parseDetail("Claim year 2019 is too far back.").message).toBe("Claim year 2019 is too far back."));
  it("turns the real 422 list into readable lines", () => {
    const p = parseDetail(fixture("validation_422").detail);
    expect(p.messages).toEqual(["Employees: Must be 1 or more", "Claim years, row 1, personnel costs: Must be 0 or more"]);
  });
  it("keeps the confirmation payload from the real 409", () => {
    const p = parseDetail(fixture("confirmation_409").detail);
    expect(p.code).toBe("confirmation_required");
    expect(p.eligibility?.verdict).toBe("unlikely");
  });
  it("lists why the AI's answer was refused, from the real 502", () => {
    const p = parseDetail(fixture("ai_rejected_502").detail);
    expect(p.code).toBe("ai_rejected");
    expect(p.message).toMatch(/failed our safety checks/);
    expect(p.messages.slice(1).join(" ")).toMatch(/numbers that are not in the client's text/);
  });
  it("explains that AI is off, from the real 503", () => {
    const p = parseDetail(fixture("ai_unavailable_503").detail);
    expect(p.code).toBe("ai_unavailable");
    expect(p.message).toMatch(/ANTHROPIC_API_KEY/);
  });
  it("copes with nonsense", () => {
    expect(parseDetail(undefined).message).toBe("Something went wrong.");
    expect(parseDetail(42).messages).toHaveLength(1);
    expect(parseDetail([{ msg: "Field required" }]).messages).toEqual(["This is required"]);
  });
});

describe("auditLabel", () => {
  const ev = (action: string, detail: Record<string, unknown> = {}): AuditEvent => ({ at: "", actor: "", action, detail });
  it("reads like a sentence", () => {
    expect(auditLabel(ev("created"))).toBe("Enquiry created");
    expect(auditLabel(ev("status_changed", { to: "reviewed" }))).toBe("Status changed to reviewed");
    expect(auditLabel(ev("status_changed", { to: "drafted", reason: "draft edited after review" }))).toBe("Reopened: draft edited after review");
    expect(auditLabel(ev("something_new"))).toBe("something new");
    expect(auditLabel(ev("ai_check", { version: 2, basis: "ai_override" }))).toBe("AI check of version 2: overrode the rules");
    expect(auditLabel(ev("ai_check", { version: 1, basis: "rules_only" }))).toBe("AI check of version 1: could not be used, rules kept");
    expect(auditLabel(ev("ai_rewrite", { version: 3 }))).toBe("AI rewrite created version 3");
    expect(auditLabel(ev("ai_translate", { version: 4 }))).toBe("German version created by AI (version 4)");
    expect(auditLabel(ev("exported", { format: "pdf", version: 2, review_notes: true }))).toBe("Exported as PDF (version 2, review copy)");
    expect(auditLabel(ev("exported", { format: "docx", version: 1, review_notes: false }))).toBe("Exported as Word (version 1)");
  });
});

describe("export links and placeholders", () => {
  it("builds the download link", () => {
    expect(exportUrl(3, "pdf", 2, true)).toMatch(/\/api\/enquiries\/3\/export\?format=pdf&version=2&review_notes=true$/);
  });
  it("counts open placeholders, including a missing title", () => {
    const draft = fixture("musterfeld").draft;
    expect(countOpenPlaceholders(draft)).toBe(1);
    expect(countOpenPlaceholders({ ...draft, title_is_placeholder: true })).toBe(2);
  });
});
