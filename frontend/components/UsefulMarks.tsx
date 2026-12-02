"use client";

/** "Useful" and "Not useful" on one AI suggestion. A second click on the same word takes the mark back. */
export function UsefulMarks({ markKey, votes, onVote, question = "Useful?" }: {
  markKey: string; votes: Record<string, boolean>; onVote: (key: string, useful: boolean | null) => void; question?: string;
}) {
  const now = votes[markKey];
  const word = (useful: boolean, label: string) => (
    <button type="button" className={`link text-xs ${now === useful ? "font-semibold underline" : ""}`} aria-pressed={now === useful}
      onClick={() => onVote(markKey, now === useful ? null : useful)}>{label}</button>
  );
  return (
    <span className="inline-flex flex-wrap items-baseline gap-2 text-xs text-muted" role="group" aria-label={question}>
      {question} {word(true, "Yes")} {word(false, "No")}
    </span>
  );
}
