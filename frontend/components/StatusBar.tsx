"use client";
import Link from "next/link";
import { useState } from "react";
import { countOpenPlaceholders } from "@/lib/draft";
import type { Draft, Status } from "@/lib/types";

interface Props {
  enquiryId: number;
  status: Status;
  draft: Draft;
  onChange: (s: Status) => Promise<void>;
}

/** Status actions. Moving forward asks for a confirmation that says what will happen. */
export function StatusBar({ enquiryId, status, draft, onChange }: Props) {
  const [asking, setAsking] = useState<Status | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const open = countOpenPlaceholders(draft);

  async function go(s: Status) {
    setBusy(true); setError(null);
    try { await onChange(s); setAsking(null); } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  }

  if (status === "sent") {
    return <p className="text-sm">Marked as sent. This enquiry is locked, so it can no longer be edited.</p>;
  }

  const question: Record<string, string> = {
    reviewed: open > 0
      ? `${open} placeholder${open === 1 ? " is" : "s are"} still open in the draft. Mark it as reviewed anyway?`
      : "Mark this draft as reviewed?",
    sent: "Mark as sent? This locks the enquiry, so it can no longer be edited.",
    drafted: "Reopen this draft for editing?",
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-4">
        <Link href={`/enquiries/${enquiryId}/edit`} className="btn-quiet">Edit intake</Link>
        {status === "drafted" && <button className="btn" onClick={() => setAsking("reviewed")}>Mark as reviewed</button>}
        {status === "reviewed" && (
          <>
            <button className="btn-quiet" onClick={() => setAsking("drafted")}>Reopen</button>
            <button className="btn" onClick={() => setAsking("sent")}>Mark as sent</button>
          </>
        )}
      </div>
      {asking && (
        <div className="space-y-2 text-sm" role="alertdialog" aria-label="Confirm status change">
          <p>{question[asking]}</p>
          <div className="flex gap-4">
            <button className="btn" disabled={busy} onClick={() => go(asking)}>{busy ? "Saving…" : "Yes, continue"}</button>
            <button className="btn-quiet" disabled={busy} onClick={() => { setAsking(null); setError(null); }}>Cancel</button>
          </div>
        </div>
      )}
      {error && <p className="err" role="alert">{error}</p>}
    </div>
  );
}
