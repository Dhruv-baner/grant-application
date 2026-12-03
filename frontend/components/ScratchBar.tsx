"use client";
import { useState } from "react";
import { api, ApiError } from "@/lib/api";

/** Shown on a demo copy that has not been saved. Save keeps it for good. Discard deletes it, after one more click. */
export function ScratchBar({ enquiryId, onSaved, onDiscarded }: { enquiryId: number; onSaved: () => void; onDiscarded: () => void }) {
  const [busy, setBusy] = useState<"save" | "discard" | null>(null);
  const [asking, setAsking] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function run(kind: "save" | "discard", fn: () => Promise<unknown>, done: () => void) {
    setBusy(kind); setError(null);
    try { await fn(); done(); } catch (e) { setError(e instanceof ApiError ? e.message : "That did not work. Try again."); setBusy(null); }
  }

  return (
    <section aria-label="Unsaved demo copy" className="space-y-2 border-y border-line py-4">
      <p className="text-sm"><strong className="font-semibold text-caution">Demo copy</strong> This is not saved yet. It disappears by itself after a few hours, unless you save it.</p>
      {!asking ? (
        <div className="flex flex-wrap items-center gap-4">
          <button className="btn" disabled={busy !== null} onClick={() => run("save", () => api.saveEnquiry(enquiryId), onSaved)}>{busy === "save" ? "Saving…" : "Save enquiry"}</button>
          <button className="btn-quiet" disabled={busy !== null} onClick={() => setAsking(true)}>Discard</button>
        </div>
      ) : (
        <div className="flex flex-wrap items-center gap-4 text-sm" role="alertdialog" aria-label="Confirm discard">
          <span>Delete this demo copy and everything on it?</span>
          <button className="btn" disabled={busy !== null} onClick={() => run("discard", () => api.discardEnquiry(enquiryId), onDiscarded)}>{busy === "discard" ? "Deleting…" : "Yes, delete it"}</button>
          <button className="btn-quiet" disabled={busy !== null} onClick={() => setAsking(false)}>Keep it</button>
        </div>
      )}
      {error && <p className="err" role="alert">{error}</p>}
    </section>
  );
}
