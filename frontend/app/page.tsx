"use client";

import { useEffect, useState } from "react";

const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

type Health = { status: string; version: string; database: string; ai_enabled: boolean };
type State =
  | { kind: "loading" }
  | { kind: "ready"; health: Health }
  | { kind: "error" };

function Row({ label, ok, detail }: { label: string; ok: boolean | null; detail: string }) {
  const dot = ok === null ? "bg-rule" : ok ? "bg-signal" : "bg-flag";
  return (
    <li className="flex items-start gap-4 py-4">
      <span aria-hidden className={`mt-1.5 h-2.5 w-2.5 shrink-0 rounded-full ${dot}`} />
      <div>
        <p className="font-medium">{label}</p>
        <p className="text-sm text-steel">{detail}</p>
      </div>
    </li>
  );
}

export default function Home() {
  const [state, setState] = useState<State>({ kind: "loading" });

  useEffect(() => {
    const ctrl = new AbortController();
    fetch(`${API}/health`, { signal: ctrl.signal })
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error("bad status"))))
      .then((health: Health) => setState({ kind: "ready", health }))
      .catch((e) => { if (e.name !== "AbortError") setState({ kind: "error" }); });
    return () => ctrl.abort();
  }, []);

  return (
    <main className="mx-auto max-w-2xl px-6 py-16">
      <h1 className="text-3xl font-semibold tracking-tight">Grant application assistant</h1>
      <p className="mt-3 max-w-prose text-steel">
        Turns a client enquiry into a first BSFZ draft for the German R&amp;D tax credit.
        The consultant reviews and signs off every draft.
      </p>

      <section aria-labelledby="status" className="mt-12 border-t border-rule">
        <h2 id="status" className="pt-6 text-lg font-medium">System status</h2>

        {state.kind === "loading" && (
          <p className="py-4 text-steel" role="status">Checking the backend…</p>
        )}

        {state.kind === "error" && (
          <div className="mt-4 border border-fail/40 bg-white p-4" role="alert">
            <p className="font-medium text-fail">Cannot reach the backend</p>
            <p className="mt-1 text-sm text-steel">
              Expected it at <code>{API}</code>. Start it with <code>make dev-backend</code>,
              then reload this page.
            </p>
          </div>
        )}

        {state.kind === "ready" && (
          <ul className="divide-y divide-rule">
            <Row label="Backend" ok detail={`Running, version ${state.health.version}`} />
            <Row
              label="Database"
              ok={state.health.database === "ok"}
              detail={state.health.database === "ok" ? "SQLite connected" : "Cannot open the database"}
            />
            <Row
              label="AI layer"
              ok={state.health.ai_enabled ? true : null}
              detail={
                state.health.ai_enabled
                  ? "On. Drafts can be improved with AI."
                  : "Off. No API key set, so drafts use the template. Everything else works."
              }
            />
          </ul>
        )}
      </section>
    </main>
  );
}
