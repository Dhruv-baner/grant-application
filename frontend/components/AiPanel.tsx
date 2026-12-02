"use client";
import { useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { AiReview } from "@/lib/types";
import { useLoad } from "@/lib/hooks";
import { useHealth } from "./Health";
import { Block, BASIS_LABEL } from "./ReviewRail";

type Kind = "check" | "rewrite" | "translate";
const WORKING: Record<Kind, string> = {
  check: "Checking with AI. This can take up to a minute.",
  rewrite: "Rewriting with AI. This can take up to a minute.",
  translate: "Translating with AI. This can take up to two minutes.",
};

interface Props {
  enquiryId: number;
  version: number;
  latest: number;
  status: string;
  language: "en" | "de";
  review: AiReview | null;
  onChanged: () => void;
}

export function AiPanel({ enquiryId, version, latest, status, language, review, onChanged }: Props) {
  const { health } = useHealth();
  const [busy, setBusy] = useState<Kind | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const on = !!health?.ai_enabled;
  const usage = useLoad((sig) => api.aiUsage(sig), [review?.created_at]);
  const canWrite = on && version === latest && status !== "sent";

  async function run(kind: Kind, fn: () => Promise<unknown>) {
    setBusy(kind); setError(null);
    try { await fn(); onChanged(); } catch (e) { setError(e instanceof ApiError ? e : null); if (!(e instanceof ApiError)) throw e; } finally { setBusy(null); usage.reload(); }
  }

  return (
    <Block title="AI assistance">
      {!on && (
        <p className="text-sm text-muted">
          Off. No API key is set, so this draft comes from the template and the R&amp;D check is rules only. Add <code>ANTHROPIC_API_KEY</code> to <code>.env</code> and restart the backend to switch it on. Everything else works.
        </p>
      )}
      <div className="space-y-4">
        <div>
          <button className="btn-quiet" disabled={!on || busy !== null} onClick={() => run("check", () => api.aiCheck(enquiryId, version === latest ? undefined : version))}>
            {busy === "check" ? "Checking…" : review ? "Check again with AI" : "Check with AI"}
          </button>
          <p className="hint">A second opinion on the R&amp;D question, and a sceptical reviewer's notes. Changes no text.</p>
        </div>
        <div>
          <button className="btn-quiet" disabled={!canWrite || language !== "en" || busy !== null} onClick={() => run("rewrite", () => api.aiRewrite(enquiryId))}>
            {busy === "rewrite" ? "Rewriting…" : "Rewrite with AI"}
          </button>
          <p className="hint">Clearer BSFZ wording from the client's own facts. Saved as a new version, so nothing is lost.</p>
        </div>
        <div>
          <button className="btn-quiet" disabled={!canWrite || language !== "en" || busy !== null} onClick={() => run("translate", () => api.aiTranslate(enquiryId))}>
            {busy === "translate" ? "Translating…" : "Create German version"}
          </button>
          <p className="hint">
            {status === "drafted" ? "Best done after you have reviewed the English. " : ""}Numbers and headings are fixed by code, and the German is checked against the English. Saved as a new version.
          </p>
        </div>
        {on && version !== latest && <p className="hint">Rewrite and translate only work on the latest version.</p>}
        {on && language === "de" && <p className="hint">This is the German version. To rewrite or translate again, open an English version.</p>}
      </div>

      {on && usage.data && !usage.data.unlimited && (
        <p className="text-xs text-muted">AI calls today: <span className="num">{usage.data.used} of {usage.data.limit}</span>. The count starts again at midnight UTC.</p>
      )}
      {busy && <p className="text-sm text-muted" role="status">{WORKING[busy]}</p>}
      {error && (
        <div className="space-y-2 text-sm" role="alert">
          <p><strong className="font-semibold text-bad">{error.message}</strong></p>
          {error.parsed.messages.length > 1 && (
            <ul className="list-disc space-y-1 pl-4">{error.parsed.messages.slice(1, 5).map((m, i) => <li key={i}>{m}</li>)}</ul>
          )}
          <p className="text-xs text-muted">Nothing was changed. Your draft is as it was.</p>
        </div>
      )}

      {review && <ReviewSummary review={review} />}
    </Block>
  );
}

function ReviewSummary({ review }: { review: AiReview }) {
  return (
    <div className="space-y-4 border-t border-line pt-4 text-sm">
      <div>
        <p className="font-medium">{BASIS_LABEL[review.final.basis]}</p>
        <p className="text-xs text-muted">Version {review.version}, model {review.models.judge}</p>
      </div>
      {review.errors.length > 0 && (
        <ul className="list-disc space-y-1 pl-4 text-caution" role="note">{review.errors.map((e, i) => <li key={i}>{e}</li>)}</ul>
      )}
      {review.questions.length > 0 && (
        <div className="space-y-2">
          <p className="font-medium">Questions to ask the client</p>
          <ul className="list-disc space-y-1 pl-4 text-muted">{review.questions.map((q, i) => <li key={i}>{q}</li>)}</ul>
        </div>
      )}
      {review.critic && (
        <div className="space-y-1">
          <p className="font-medium">Sceptical reviewer</p>
          <p className="text-muted">{review.critic.overall || "No overall comment."}</p>
          <p className="text-xs text-muted">
            {review.critic.points.length === 0 ? "No weak points found." : `${review.critic.points.length} point${review.critic.points.length === 1 ? "" : "s"}, shown under the sections they refer to.`}
          </p>
        </div>
      )}
    </div>
  );
}
