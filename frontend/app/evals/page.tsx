"use client";
import { useState } from "react";
import { EvalsView } from "@/components/EvalsView";
import { ErrorBox, PageTitle, Skeleton } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { useLoad } from "@/lib/hooks";
import type { EvalReport } from "@/lib/types";

export default function EvalsPage() {
  const saved = useLoad((s) => api.evalsReport(s), []);
  const [fresh, setFresh] = useState<EvalReport | null>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const report = fresh ?? saved.data;

  async function rerun() {
    setRunning(true); setError(null);
    try { setFresh(await api.evalsRun()); } catch (e) { setError(e instanceof ApiError ? e.message : "Could not run the check."); } finally { setRunning(false); }
  }

  return (
    <div className="space-y-10">
      <PageTitle title="Evals" />
      {saved.loading && !report && <Skeleton />}
      {saved.error && !report && <ErrorBox title="Cannot load the evaluation">{saved.error.message}</ErrorBox>}
      {error && <p className="err" role="alert">{error}</p>}
      {saved.data === null && !fresh && !saved.loading && (
        <div className="space-y-4">
          <p className="max-w-prose text-muted">No evaluation has been saved yet. Run the free rules check now, or save one with <code>make evals</code>.</p>
          <button className="btn" onClick={rerun} disabled={running}>{running ? "Running…" : "Run the rules check"}</button>
        </div>
      )}
      {report && <EvalsView report={report} onRerun={rerun} rerunning={running} />}
    </div>
  );
}
