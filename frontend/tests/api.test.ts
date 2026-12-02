import { afterEach, describe, expect, it, vi } from "vitest";
import { api, ApiError } from "@/lib/api";

const reply = (status: number, body: unknown) => vi.fn().mockResolvedValue({ ok: status < 400, status, json: async () => body });
afterEach(() => vi.unstubAllGlobals());

describe("api client", () => {
  it("explains an unreachable backend", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("fetch failed")));
    const err = await api.listEnquiries().catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(0);
    expect(err.message).toMatch(/Cannot reach the backend/);
    expect(err.message).toMatch(/make dev-backend/);
  });
  it("lets a cancelled request stay a cancellation", async () => {
    const abort = Object.assign(new Error("aborted"), { name: "AbortError" });
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(abort));
    await expect(api.listEnquiries()).rejects.toMatchObject({ name: "AbortError" });
  });
  it("turns a 409 into a confirmation error with the eligibility result", async () => {
    vi.stubGlobal("fetch", reply(409, { detail: { code: "confirmation_required", message: "Confirm", eligibility: { verdict: "unlikely" } } }));
    const err = await api.create({} as never, false).catch((e) => e);
    expect(err.code).toBe("confirmation_required");
    expect(err.parsed.eligibility.verdict).toBe("unlikely");
  });
  it("turns a 404 into its message", async () => {
    vi.stubGlobal("fetch", reply(404, { detail: "Enquiry 9 does not exist." }));
    const err = await api.getEnquiry(9).catch((e) => e);
    expect(err.status).toBe(404);
    expect(err.message).toBe("Enquiry 9 does not exist.");
  });
  it("copes with an error body that is not JSON", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false, status: 500, json: async () => { throw new Error("no json"); } }));
    const err = await api.health().catch((e) => e);
    expect(err.message).toBe("Request failed (500).");
  });
  it("asks for the AI check of a specific version, or of the latest", async () => {
    const f = reply(200, { version: 1 });
    vi.stubGlobal("fetch", f);
    await api.aiCheck(5);
    await api.aiCheck(5, 2);
    await api.aiReview(5);
    await api.aiReview(5, 3);
    const urls = f.mock.calls.map((c) => String(c[0]).replace(/^.*\/api/, "/api"));
    expect(urls).toEqual(["/api/enquiries/5/ai/check", "/api/enquiries/5/ai/check?version=2",
      "/api/enquiries/5/ai/review", "/api/enquiries/5/ai/review?version=3"]);
    expect(f.mock.calls[0][1].method).toBe("POST");
  });
  it("turns a refused AI answer into an error with its reasons", async () => {
    vi.stubGlobal("fetch", reply(502, { detail: { code: "ai_rejected", message: "The AI's answer failed our safety checks twice.", reasons: ["summary: numbers that are not in the client's text: ['2031']"] } }));
    const err = await api.aiRewrite(1).catch((e) => e);
    expect(err.code).toBe("ai_rejected");
    expect(err.parsed.messages).toHaveLength(2);
  });
  it("sends the confirmation flag with a create", async () => {
    const f = reply(201, { id: 1 });
    vi.stubGlobal("fetch", f);
    await api.create({ company_name: "x" } as never, true);
    const [url, init] = f.mock.calls[0];
    expect(url).toMatch(/\/api\/enquiries$/);
    expect(JSON.parse(init.body)).toEqual({ intake: { company_name: "x" }, confirm_low_eligibility: true });
  });
});
