"use client";
import { useState } from "react";
import { api, ApiError } from "@/lib/api";
import { useHealth } from "./Health";

/** Clears the whole queue so the demo can start from nothing. It only appears when the backend has been told to allow it. */
export function ClearQueue({ onCleared }: { onCleared: () => void }) {
  const { health } = useHealth();
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (!health?.demo_reset) return null;

  async function clear() {
    setBusy(true); setError(null);
    try { await api.resetDemo(); setAsking(false); onCleared(); } catch (e) { setError(e instanceof ApiError ? e.message : "Could not clear the queue."); } finally { setBusy(false); }
  }
  return (
    <div className="space-y-2 border-t border-line pt-6 text-sm">
      {!asking ? (
        <button className="link" onClick={() => setAsking(true)}>Clear the whole queue (demo only)</button>
      ) : (
        <div className="flex flex-wrap items-center gap-4" role="alertdialog" aria-label="Confirm clearing the queue">
          <span>Delete every enquiry, saved or not? This cannot be undone.</span>
          <button className="btn" disabled={busy} onClick={clear}>{busy ? "Clearing…" : "Yes, clear it"}</button>
          <button className="btn-quiet" disabled={busy} onClick={() => setAsking(false)}>Keep them</button>
        </div>
      )}
      {error && <p className="err" role="alert">{error}</p>}
    </div>
  );
}
