import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";
import { DemoFooter } from "@/components/DemoFooter";
import { DocumentIntake } from "@/components/DocumentIntake";
import { HealthContext } from "@/components/Health";
import { emptyForm } from "@/lib/form";
import { aiStatus } from "@/lib/status";
import { api } from "@/lib/api";

describe("the demo footer", () => {
  it("says what a visitor needs to know, quietly, at the foot of the page", () => {
    const out = renderToStaticMarkup(<DemoFooter on />);
    expect(out).toMatch(/^<footer/);
    expect(out).toContain("Demo with sample data");
    expect(out).toContain("Anyone with this link can see what is entered here");
    expect(out).toContain("made-up details only");
    expect(out).not.toMatch(/Public demo|<strong/);                       // no warning box, no label
  });
  it("is not shown on a laptop", () => {
    expect(renderToStaticMarkup(<DemoFooter on={false} />)).toBe("");
  });
  it("is controlled by one setting made when the site is built", () => {
    vi.stubEnv("NEXT_PUBLIC_DEMO", "true");
    expect(renderToStaticMarkup(<DemoFooter />)).toContain("Demo with sample data");
    vi.stubEnv("NEXT_PUBLIC_DEMO", "false");
    expect(renderToStaticMarkup(<DemoFooter />)).toBe("");
  });
  it("puts a hint where real client text is most likely to be pasted, on the hosted demo only", () => {
    const withAi = (demo: boolean) => renderToStaticMarkup(
      <HealthContext.Provider value={{ health: { status: "ok", version: "x", database: "ok", ai_enabled: true }, offline: false, loading: false }}>
        <DocumentIntake form={emptyForm(2026)} onApply={() => {}} demo={demo} />
      </HealthContext.Provider>);
    expect(withAi(true)).toContain("Paste made-up or sample text only. This site is public.");
    expect(withAi(false)).not.toContain("This site is public");
  });
});

describe("the status words", () => {
  const h = (ai: boolean) => ({ status: "ok", version: "x", database: "ok" as const, ai_enabled: ai });
  it("say enabled or disabled, never on or off", () => {
    expect(aiStatus(h(true), false, false)).toBe("AI enabled");
    expect(aiStatus(h(false), false, false)).toBe("AI disabled");
  });
  it("say when the backend cannot be reached, or is still being checked", () => {
    expect(aiStatus(null, true, false)).toBe("Backend offline");
    expect(aiStatus(null, false, true)).toBe("Checking backend");
    expect(aiStatus(null, false, false)).toBe("Checking backend");
    expect(aiStatus(h(true), true, false)).toBe("Backend offline");
  });
});

describe("the daily limit", () => {
  afterEach(() => vi.unstubAllGlobals());
  it("is read from the usage endpoint", async () => {
    const f = vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => ({ used: 4, limit: 150, unlimited: false }) });
    vi.stubGlobal("fetch", f);
    expect(await api.aiUsage()).toEqual({ used: 4, limit: 150, unlimited: false });
    expect(String(f.mock.calls[0][0])).toMatch(/\/api\/ai\/usage$/);
  });
  it("turns a refusal into a message that says when it resets", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false, status: 429, json: async () => ({ detail: { code: "ai_limit",
      message: "The daily AI limit of 150 calls has been reached. It resets at midnight UTC. Everything except the AI actions still works.", reasons: [] } }) }));
    const err = await api.aiCheck(1).catch((e) => e);
    expect(err.code).toBe("ai_limit");
    expect(err.message).toContain("resets at midnight UTC");
  });
});
