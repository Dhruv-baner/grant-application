import { readFileSync } from "node:fs";
import path from "node:path";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ClearQueue } from "@/components/ClearQueue";
import { DocumentIntake } from "@/components/DocumentIntake";
import { HealthContext } from "@/components/Health";
import { QueueList } from "@/components/QueueList";
import { ScratchBar } from "@/components/ScratchBar";
import { api } from "@/lib/api";
import { emptyForm } from "@/lib/form";
import { _forget, browserId } from "@/lib/owner";
import { savedRows } from "@/lib/queue";
import { SAMPLES, SAMPLE_ENQUIRY_TEXT } from "@/lib/samples";
import type { EnquirySummary } from "@/lib/types";

const fx = <T,>(n: string): T => JSON.parse(readFileSync(path.join(__dirname, "fixtures", `${n}.json`), "utf8"));
const queue = fx<EnquirySummary[]>("queue");
const html = (el: React.ReactElement) => renderToStaticMarkup(el);
const noop = () => {};
const withHealth = (h: object, el: React.ReactElement) => (
  <HealthContext.Provider value={{ health: { status: "ok", version: "x", database: "ok", ai_enabled: true, ...h }, offline: false, loading: false }}>{el}</HealthContext.Provider>
);

// ---- the id each browser keeps ----------------------------------------------------------------------
describe("the browser id", () => {
  const VALID = /^[A-Za-z0-9_-]{16,40}$/;
  const store = () => { const m = new Map<string, string>(); return { m, ls: { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => void m.set(k, v) } }; };
  beforeEach(() => _forget());
  afterEach(() => vi.unstubAllGlobals());

  it("is a random id the backend will accept, and the same every time in one browser", () => {
    const { m, ls } = store(); vi.stubGlobal("localStorage", ls);
    const a = browserId();
    expect(a).toMatch(VALID);
    expect(browserId()).toBe(a);
    expect(m.get("margin:browser-id")).toBe(a);
  });
  it("is kept across visits, and is different for different browsers", () => {
    const one = store(); vi.stubGlobal("localStorage", one.ls);
    const first = browserId();
    _forget();                                                   // a new visit in the same browser
    expect(browserId()).toBe(first);
    const two = store(); vi.stubGlobal("localStorage", two.ls); _forget();
    expect(browserId()).not.toBe(first);
  });
  it("replaces a damaged stored value instead of sending it", () => {
    const { m, ls } = store(); m.set("margin:browser-id", "bad value!"); vi.stubGlobal("localStorage", ls);
    const id = browserId();
    expect(id).toMatch(VALID);
    expect(id).not.toBe("bad value!");
    expect(m.get("margin:browser-id")).toBe(id);
  });
  it("still works, with one steady id, when the browser blocks storage", () => {
    vi.stubGlobal("localStorage", { getItem: () => { throw new Error("blocked"); }, setItem: () => { throw new Error("blocked"); } });
    const id = browserId();
    expect(id).toMatch(VALID);
    expect(browserId()).toBe(id);
  });
});

// ---- talking to the server --------------------------------------------------------------------------
describe("the calls for demo copies", () => {
  afterEach(() => vi.unstubAllGlobals());
  const ok = (body: unknown = {}) => vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => body });

  it("sends the browser id with every call", async () => {
    const f = ok([]); vi.stubGlobal("fetch", f);
    await api.listEnquiries(); await api.create({} as never, false); await api.audit(1);
    for (const call of f.mock.calls) expect(call[1].headers["X-Scratch-Owner"]).toMatch(/^[A-Za-z0-9_-]{16,40}$/);
  });
  it("makes an ordinary enquiry unless asked for a demo copy", async () => {
    const f = ok(); vi.stubGlobal("fetch", f);
    await api.create({} as never, false);
    await api.create({} as never, true, true);
    expect(JSON.parse(f.mock.calls[0][1].body)).toEqual({ intake: {}, confirm_low_eligibility: false });
    expect(JSON.parse(f.mock.calls[1][1].body)).toEqual({ intake: {}, confirm_low_eligibility: true, scratch: true });
  });
  it("saves, discards and clears with the right method and address", async () => {
    const f = ok(); vi.stubGlobal("fetch", f);
    await api.saveEnquiry(7); await api.discardEnquiry(7); await api.resetDemo();
    const seen = f.mock.calls.map((c) => [String(c[0]).replace(/^.*\/api/, "/api"), c[1].method]);
    expect(seen).toEqual([["/api/enquiries/7/save", "POST"], ["/api/enquiries/7", "DELETE"], ["/api/demo/reset", "POST"]]);
    expect(JSON.parse(f.mock.calls[2][1].body)).toEqual({ confirm: true });
  });
  it("turns a refusal into a readable message", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false, status: 409, json: async () => ({ detail: "Only an unsaved demo copy can be discarded. A saved enquiry keeps its history." }) }));
    const err = await api.discardEnquiry(1).catch((e) => e);
    expect(err.status).toBe(409);
    expect(err.message).toContain("keeps its history");
  });
});

// ---- the bar on an unsaved copy ---------------------------------------------------------------------
describe("the bar on a demo copy", () => {
  it("says it is not saved and offers Save and Discard in plain words", () => {
    const out = html(<ScratchBar enquiryId={3} onSaved={noop} onDiscarded={noop} />);
    expect(out).toContain("Demo copy");
    expect(out).toContain("This is not saved yet");
    expect(out).toContain("disappears by itself after a few hours");
    expect(out).toContain(">Save enquiry<");
    expect(out).toContain(">Discard<");
    expect(out).not.toContain("Yes, delete it");                         // the deleting question only appears after Discard is pressed
  });
});

// ---- the queue --------------------------------------------------------------------------------------
describe("the queue with demo copies", () => {
  const rows: EnquirySummary[] = [{ ...queue[0], id: 91, scratch: true }, { ...queue[1], id: 92, scratch: false }, { ...queue[2], id: 93 }];
  it("marks an unsaved copy, and only that one", () => {
    const out = html(<QueueList rows={rows} />);
    expect((out.match(/Demo copy, not saved/g) ?? []).length).toBe(1);
    expect(out.indexOf("Demo copy, not saved")).toBeLessThan(out.indexOf(queue[1].company_name));
  });
  it("keeps demo copies out of the pipeline totals", () => {
    expect(savedRows(rows).map((r) => r.id)).toEqual([92, 93]);
    expect(savedRows([{ ...queue[0], scratch: true }])).toEqual([]);
    expect(savedRows(queue)).toHaveLength(queue.length);               // rows with no flag at all are saved ones
  });
});

describe("clearing the queue", () => {
  it("is not offered unless the backend allows it", () => {
    expect(html(withHealth({ demo_reset: false }, <ClearQueue onCleared={noop} />))).toBe("");
    expect(html(withHealth({}, <ClearQueue onCleared={noop} />))).toBe("");
  });
  it("is offered quietly when it is allowed, with the question asked only after the first click", () => {
    const out = html(withHealth({ demo_reset: true }, <ClearQueue onCleared={noop} />));
    expect(out).toContain("Clear the whole queue (demo only)");
    expect(out).not.toContain("This cannot be undone");
  });
});

// ---- the sample enquiry for the reader --------------------------------------------------------------
describe("the sample enquiry", () => {
  const file = readFileSync(path.join(__dirname, "../../backend/fixtures/samples/musterfeld_enquiry.txt"), "utf8").trimEnd();
  it("is exactly the text the backend tests check, so what is pasted can be read", () => {
    expect(SAMPLE_ENQUIRY_TEXT).toBe(file);
    for (const needle of ["85 employees", "EUR 14 million", "EUR 280,000", "EUR 50,000", "EUR 20,000", "March 2025", "claiming for 2026"]) expect(SAMPLE_ENQUIRY_TEXT).toContain(needle);
  });
  it("matches the numbers in the prefilled form, so the demo agrees with itself", () => {
    const f = SAMPLES.find((s) => s.id === "musterfeld")!.form(2026);
    expect(f.employees).toBe("85");
    expect(f.annual_revenue).toBe("14000000");
    expect(f.years.find((y) => y.year === "2026")).toMatchObject({ personnel: "280000", contractors: "50000", depreciation: "20000" });
  });
  it("can be put into the reader with one click, but only when the AI is enabled", () => {
    const on = html(withHealth({ ai_enabled: true }, <DocumentIntake form={emptyForm(2026)} onApply={noop} demo={false} />));
    expect(on).toContain("Use the sample enquiry");
    expect(on).not.toMatch(/<button[^>]*disabled=""[^>]*>Use the sample enquiry/);
    const off = html(withHealth({ ai_enabled: false }, <DocumentIntake form={emptyForm(2026)} onApply={noop} demo={false} />));
    expect(off).toMatch(/<button[^>]*disabled=""[^>]*>Use the sample enquiry/);
  });
});
