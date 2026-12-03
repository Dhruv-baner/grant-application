import { parseDetail, type ParsedError } from "./errors";
import { browserId } from "./owner";
import type {
  Answer, AiReview, AiUsage, AuditEvent, CalcResult, Decision, EvalReport, FeedbackSummary, SavedEvalRun, FeedbackTarget, ResearchRun, SchemeMatches, SchemesList, SuggestResult, Draft, EligibilityResult, EnquiryDetail, EnquirySummary, Health, Intake, Status, VersionInfo,
} from "./types";

export const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export class ApiError extends Error {
  status: number;
  parsed: ParsedError;
  constructor(status: number, parsed: ParsedError) {
    super(parsed.message);
    this.status = status;
    this.parsed = parsed;
  }
  get code() { return this.parsed.code; }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API}${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", "X-Scratch-Owner": browserId(), ...(init.headers ?? {}) },
    });
  } catch (err) {
    if ((err as Error).name === "AbortError") throw err;
    throw new ApiError(0, parseDetail(`Cannot reach the backend at ${API}. Start it with "make dev-backend".`));
  }
  if (!res.ok) {
    let detail: unknown = `Request failed (${res.status}).`;
    try { detail = (await res.json()).detail ?? detail; } catch { /* keep the generic message */ }
    throw new ApiError(res.status, parseDetail(detail));
  }
  return (await res.json()) as T;
}

const post = <T,>(path: string, body: unknown, signal?: AbortSignal) =>
  request<T>(path, { method: "POST", body: JSON.stringify(body), signal });
const put = <T,>(path: string, body: unknown) => request<T>(path, { method: "PUT", body: JSON.stringify(body) });

export const api = {
  health: (signal?: AbortSignal) => request<Health>("/health", { signal }),
  listEnquiries: (signal?: AbortSignal) => request<EnquirySummary[]>("/api/enquiries", { signal }),
  getEnquiry: (id: number, signal?: AbortSignal) => request<EnquiryDetail>(`/api/enquiries/${id}`, { signal }),
  getVersion: (id: number, v: number, signal?: AbortSignal) =>
    request<EnquiryDetail>(`/api/enquiries/${id}/versions/${v}`, { signal }),
  versions: (id: number, signal?: AbortSignal) => request<VersionInfo[]>(`/api/enquiries/${id}/versions`, { signal }),
  audit: (id: number, signal?: AbortSignal) => request<AuditEvent[]>(`/api/enquiries/${id}/audit`, { signal }),
  create: (intake: Intake, confirm: boolean, scratch = false) =>
    post<EnquiryDetail>("/api/enquiries", { intake, confirm_low_eligibility: confirm, ...(scratch ? { scratch: true } : {}) }),
  saveEnquiry: (id: number) => post<EnquiryDetail>(`/api/enquiries/${id}/save`, {}),
  discardEnquiry: (id: number) => request<{ discarded: number }>(`/api/enquiries/${id}`, { method: "DELETE" }),
  resetDemo: () => post<{ deleted: number }>("/api/demo/reset", { confirm: true }),
  updateIntake: (id: number, intake: Intake, confirm: boolean) =>
    put<EnquiryDetail>(`/api/enquiries/${id}/intake`, { intake, confirm_low_eligibility: confirm }),
  editDraft: (id: number, edit: { title?: string; sections?: Record<string, { text?: string; bullets?: string[] }> }) =>
    put<EnquiryDetail>(`/api/enquiries/${id}/draft`, edit),
  setStatus: (id: number, status: Status) =>
    request<EnquiryDetail>(`/api/enquiries/${id}/status`, { method: "PATCH", body: JSON.stringify({ status }) }),
  aiReview: (id: number, version?: number, signal?: AbortSignal) =>
    request<AiReview | null>(`/api/enquiries/${id}/ai/review${version ? `?version=${version}` : ""}`, { signal }),
  aiCheck: (id: number, version?: number) =>
    post<AiReview>(`/api/enquiries/${id}/ai/check${version ? `?version=${version}` : ""}`, {}),
  aiRewrite: (id: number, answers: Answer[] = []) => post<EnquiryDetail>(`/api/enquiries/${id}/ai/rewrite`, { answers }),
  aiTranslate: (id: number) => post<EnquiryDetail>(`/api/enquiries/${id}/ai/translate`, {}),
  evalsReport: (signal?: AbortSignal) => request<EvalReport | null>("/api/evals/report", { signal }),
  evalsRun: () => post<EvalReport>("/api/evals/run", {}),
  aiEvalReport: (signal?: AbortSignal) => request<SavedEvalRun | null>("/api/evals/ai-report", { signal }),
  runAiEval: (scope: "frozen" | "all" = "frozen") => post<SavedEvalRun>("/api/evals/run-ai", { scope }),
  schemes: (signal?: AbortSignal) => request<SchemesList>("/api/schemes", { signal }),
  matchSchemes: (id: number, netherlands: boolean | null, signal?: AbortSignal) =>
    request<SchemeMatches>(`/api/enquiries/${id}/schemes${netherlands === null ? "" : `?netherlands=${netherlands}`}`, { signal }),
  research: (id: number, signal?: AbortSignal) => request<ResearchRun | null>(`/api/enquiries/${id}/research`, { signal }),
  runResearch: (id: number, website: string | null) => post<ResearchRun>(`/api/enquiries/${id}/research`, { website: website || null }),
  decideFinding: (id: number, runId: number, index: number, decision: Decision) =>
    put<ResearchRun>(`/api/enquiries/${id}/research/${runId}/decision`, { index, decision }),
  researchExamples: (signal?: AbortSignal) => request<string[]>("/api/research/examples", { signal }),
  saveExample: (id: number, name: string) => post<{ saved: string }>(`/api/enquiries/${id}/research/save-example`, { name }),
  replayExample: (id: number, name: string) => post<ResearchRun>(`/api/enquiries/${id}/research/replay`, { name }),
  aiUsage: (signal?: AbortSignal) => request<AiUsage>("/api/ai/usage", { signal }),
  feedback: (id: number, version?: number, signal?: AbortSignal) =>
    request<{ votes: Record<string, boolean> }>(`/api/enquiries/${id}/feedback${version ? `?version=${version}` : ""}`, { signal }),
  vote: (id: number, version: number, target: FeedbackTarget, ref: string, useful: boolean | null) =>
    put<{ votes: Record<string, boolean> }>(`/api/enquiries/${id}/feedback`, { version, target, ref, useful }),
  feedbackSummary: (signal?: AbortSignal) => request<FeedbackSummary>("/api/feedback/summary", { signal }),
  suggestFromText: (text: string) => post<SuggestResult>("/api/intake/suggest", { text }),
  suggestFromFile: (file: File) =>
    request<SuggestResult>(`/api/intake/suggest-file?filename=${encodeURIComponent(file.name)}`,
      { method: "POST", body: file, headers: { "Content-Type": "application/octet-stream" } }),
  seed: () => post<{ created: string[]; skipped: string[] }>("/api/demo/seed", {}),
  calculate: (body: unknown, signal?: AbortSignal) => post<CalcResult>("/api/calculate", body, signal),
  eligibility: (body: unknown, signal?: AbortSignal) => post<EligibilityResult>("/api/eligibility", body, signal),
};

export type ExportFormat = "docx" | "pdf";

/** A plain link the browser downloads. The server builds the file from the saved draft. */
export const exportUrl = (id: number, fmt: ExportFormat, version: number, reviewNotes: boolean) =>
  `${API}/api/enquiries/${id}/export?format=${fmt}&version=${version}&review_notes=${reviewNotes}`;

export type { Draft };
