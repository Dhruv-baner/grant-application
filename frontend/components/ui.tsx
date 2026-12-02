import type { ReactNode } from "react";
import { RATING_LABEL, STATUS_LABEL, VERDICT_LABEL } from "@/lib/format";
import type { RatingLevel, Status, Verdict } from "@/lib/types";

/* Status is a plain word. Colour only ever sits on the word itself. */
const RATING_STYLE: Record<RatingLevel, string> = { strong: "text-ink", needs_review: "text-caution", weak: "text-bad" };
const VERDICT_STYLE: Record<Verdict, string> = {
  likely_rd: "text-ink", borderline: "text-caution", unlikely: "text-bad", needs_info: "text-muted", not_eligible: "text-bad",
};
const STATUS_STYLE: Record<Status, string> = { drafted: "text-muted", reviewed: "text-ink", sent: "text-ink font-semibold" };

export function RatingBadge({ level }: { level: RatingLevel }) {
  return <span className={`text-sm font-medium ${RATING_STYLE[level]}`}>{RATING_LABEL[level]}</span>;
}

export function VerdictChip({ verdict }: { verdict: Verdict }) {
  return <span className={`text-sm font-medium ${VERDICT_STYLE[verdict]}`} title="Rule-based triage of the project text">{VERDICT_LABEL[verdict]}</span>;
}

export function StatusChip({ status }: { status: Status }) {
  return <span className={`text-sm font-medium ${STATUS_STYLE[status]}`}>{STATUS_LABEL[status]}</span>;
}

/** A warning is a bold word and a plain sentence. */
export function Warning({ children, label = "Warning" }: { children: ReactNode; label?: string }) {
  return <p className="text-sm" role="note"><strong className="font-semibold text-bad">{label}</strong> {children}</p>;
}

export function ErrorBox({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div role="alert" className="space-y-2 text-sm">
      <p><strong className="font-semibold text-bad">{title}</strong></p>
      {children && <div>{children}</div>}
      {action && <div className="pt-2">{action}</div>}
    </div>
  );
}

export function Skeleton({ lines = 3 }: { lines?: number }) {
  return <p role="status" className="text-sm text-muted">Loading{lines > 0 ? "…" : ""}</p>;
}

export function PageTitle({ title, children }: { title: ReactNode; children?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-4">
      <h1 className="font-serif text-xl font-semibold">{title}</h1>
      {children}
    </div>
  );
}
