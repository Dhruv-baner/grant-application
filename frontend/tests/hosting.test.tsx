import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";
import { DemoNotice } from "@/components/DemoNotice";
import { api } from "@/lib/api";

describe("the public demo notice", () => {
  it("says what a visitor needs to know, in plain words", () => {
    const out = renderToStaticMarkup(<DemoNotice on />);
    expect(out).toContain("Public demo");
    expect(out).toContain("Anyone with this link can see everything here");
    expect(out).toContain("do not enter real client data");
    expect(out).toContain("daily limit");
  });
  it("is not shown on a laptop", () => {
    expect(renderToStaticMarkup(<DemoNotice on={false} />)).toBe("");
  });
  it("is controlled by one setting made when the site is built", () => {
    vi.stubEnv("NEXT_PUBLIC_DEMO", "true");
    expect(renderToStaticMarkup(<DemoNotice />)).toContain("Public demo");
    vi.stubEnv("NEXT_PUBLIC_DEMO", "false");
    expect(renderToStaticMarkup(<DemoNotice />)).toBe("");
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
