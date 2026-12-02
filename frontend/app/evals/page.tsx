"use client";
import { useState } from "react";
import { EvalsView } from "@/components/EvalsView";
import { useHealth } from "@/components/Health";
import { ErrorBox, PageTitle, Skeleton } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { useLoad } from "@/lib/hooks";
import type { EvalReport, SavedEvalRun } from "@/lib/types";

export default function EvalsPage() {
  const { health } = useHealth();
  const saved = useLoad((s) => api.evalsReport(s), []);
  const savedAi = useLoad((s) => api.aiEvalReport(s), []);
  const feedback = useLoad((s) => api.feedbackSummary(s), []);
  const [fresh, setFresh] = useState<EvalReport | null>(null);
  const [freshAi, setFreshAi] = useState<SavedEvalRun | null>(null);
  const [running, setRunning] = useState(false);
  const [runningAi, setRunningAi] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [aiError, setAiError] = useState<string | null>(null);
  const report = fresh ?? saved.data;

  async function rerun() {
    setRunning(true); setError(null);
    try { setFresh(await api.evalsRun()); } catch (e) { setError(e instanceof ApiError ? e.message : "Could not run the check."); } finally { setRunning(false); }
  }
  async function runAi(scope: "frozen" | "all") {
    setRunningAi(true); setAiError(null);
    try { setFreshAi(await api.runAiEval(scope)); savedAi.reload(); }
    catch (e) { setAiError(e instanceof ApiError ? e.message : "Could not measure the AI."); }
    finally { setRunningAi(false); }
  }

  return (
    <div className="space-y-10">
      <PageTitle title="Evals" />
      {saved.loading && !report && <Skeleton />}
      {saved.error && !report && <ErrorBox title="Cannot load the evaluation">{saved.error.message}</ErrorBox>}
      {error && <p className="err" role="alert">{error}</p>}
      {saved.data === null && !fresh && !saved.loading && (
        <div className="space-y-4">
          <p className="max-w-prose text-muted">Nothing has been measured yet. The rules check is free, so start there.</p>
          <button className="btn" onClick={rerun} disabled={running}>{running ? "Running…" : "Run the rules check"}</button>
        </div>
      )}
      {report && (
        <EvalsView report={report} aiRun={freshAi ?? savedAi.data} aiEnabled={!!health?.ai_enabled} onRunAi={runAi} runningAi={runningAi}
          aiError={aiError} onRerun={rerun} rerunning={running} feedback={feedback.data} />
      )}
    </div>
  );
}
