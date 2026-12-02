"use client";
import { useState } from "react";
import { api, ApiError } from "@/lib/api";
import { useLoad } from "@/lib/hooks";
import type { AiReview, Answer } from "@/lib/types";
import { useHealth } from "./Health";
import { Block, BASIS_LABEL } from "./ReviewRail";
import { UsefulMarks } from "./UsefulMarks";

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
  votes: Record<string, boolean>;
  onVote: (key: string, useful: boolean | null) => void;
  onChanged: () => void;
}

export function AiPanel({ enquiryId, version, latest, status, language, review, votes, onVote, onChanged }: Props) {
  const { health } = useHealth();
  const [busy, setBusy] = useState<Kind | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [answers, setAnswers] = useState<Record<number, string>>({});
  const on = !!health?.ai_enabled;
  const usage = useLoad((sig) => api.aiUsage(sig), [review?.created_at]);
  const canWrite = on && version === latest && status !== "sent" && language === "en";
  const given: Answer[] = (review?.questions ?? []).flatMap((q, i) => (answers[i]?.trim() ? [{ question: q, answer: answers[i].trim() }] : []));

  async function run(kind: Kind, fn: () => Promise<unknown>) {
    setBusy(kind); setError(null);
    try { await fn(); setAnswers({}); onChanged(); } catch (e) { setError(e instanceof ApiError ? e : null); if (!(e instanceof ApiError)) throw e; } finally { setBusy(null); usage.reload(); }
  }

  return (
    <Block title="AI assistance">
      {!on && (
        <p className="text-sm text-muted">
          Disabled. No API key is set, so this draft comes from the template and the R&amp;D check is rules only. Add <code>ANTHROPIC_API_KEY</code> to <code>.env</code> and restart the backend to switch it on. Everything else works.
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
          <button className="btn-quiet" disabled={!canWrite || busy !== null} onClick={() => run("rewrite", () => api.aiRewrite(enquiryId))}>
            {busy === "rewrite" ? "Rewriting…" : "Rewrite with AI"}
          </button>
          <p className="hint">Clearer BSFZ wording from the client's own facts. Saved as a new version, so nothing is lost.</p>
        </div>
        <div>
          <button className="btn-quiet" disabled={!canWrite || busy !== null} onClick={() => run("translate", () => api.aiTranslate(enquiryId))}>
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

      {review && (
        <ReviewSummary review={review} votes={votes} onVote={onVote} answers={answers} onAnswer={(i, v) => setAnswers((a) => ({ ...a, [i]: v }))}
          canAnswer={canWrite} busy={busy !== null} given={given.length}
          onRewrite={() => run("rewrite", () => api.aiRewrite(enquiryId, given))} />
      )}
    </Block>
  );
}

function ReviewSummary({ review, votes, onVote, answers, onAnswer, canAnswer, busy, given, onRewrite }: {
  review: AiReview; votes: Record<string, boolean>; onVote: (key: string, useful: boolean | null) => void;
  answers: Record<number, string>; onAnswer: (i: number, v: string) => void; canAnswer: boolean; busy: boolean; given: number; onRewrite: () => void;
}) {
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
        <div className="space-y-4">
          <div>
            <p className="font-medium">Questions to ask the client</p>
            <p className="hint">{canAnswer ? "Type what the client says, then rewrite. The answers are used as facts, and are checked like everything else." : "Open the latest English version to answer these."}</p>
          </div>
          <ol className="space-y-4">
            {review.questions.map((q, i) => (
              <li key={i} className="space-y-2">
                <label htmlFor={`answer-${i}`} className="label font-normal">{q}</label>
                {canAnswer && <textarea id={`answer-${i}`} className="input" rows={2} maxLength={2000} value={answers[i] ?? ""} onChange={(e) => onAnswer(i, e.target.value)} />}
                <UsefulMarks markKey={`question:${i}`} votes={votes} onVote={onVote} />
              </li>
            ))}
          </ol>
          {canAnswer && (
            <button className="btn" disabled={busy || given === 0} onClick={onRewrite}>
              {busy ? "Working…" : given === 0 ? "Rewrite using my answers" : `Rewrite using ${given} answer${given === 1 ? "" : "s"}`}
            </button>
          )}
        </div>
      )}
      {review.critic && (
        <div className="space-y-1">
          <p className="font-medium">Sceptical reviewer</p>
          <p className="text-muted">{review.critic.overall || "No overall comment."}</p>
          <p className="text-xs text-muted">
            {review.critic.points.length === 0 ? "No weak points found." : `${review.critic.points.length} point${review.critic.points.length === 1 ? "" : "s"}, shown in the margin beside the passages they refer to.`}
          </p>
        </div>
      )}
    </div>
  );
}
