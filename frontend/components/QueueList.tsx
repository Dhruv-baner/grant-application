import Link from "next/link";
import { eur0, when } from "@/lib/format";
import { leftToDo } from "@/lib/ready";
import type { EnquirySummary } from "@/lib/types";
import { RatingBadge, StatusChip, VerdictChip } from "./ui";

const COLS = "md:grid-cols-[minmax(0,2.2fr)_100px_120px_130px_130px_110px]";

export function QueueList({ rows }: { rows: EnquirySummary[] }) {
  return (
    <div role="table" aria-label="Enquiries">
      <div role="row" className={`hidden gap-4 border-b border-ink py-2 text-xs text-muted md:grid ${COLS}`}>
        <span role="columnheader">Company</span>
        <span role="columnheader">Status</span>
        <span role="columnheader">R&amp;D check</span>
        <span role="columnheader">Draft quality</span>
        <span role="columnheader" className="text-right">Indicative credit</span>
        <span role="columnheader" className="text-right">Updated</span>
      </div>
      {rows.map((r) => (
        <div key={r.id} role="row" className={`grid items-center gap-x-4 gap-y-1 border-b border-line py-4 ${COLS}`}>
          <div role="cell">
            <Link href={`/enquiries/${r.id}`} className="text-base font-medium text-accent underline-offset-4 hover:underline">{r.company_name}</Link>
            <p className="text-xs text-muted">Enquiry {r.id}, version {r.version}</p>
            {r.scratch && <p className="text-xs font-medium text-caution">Demo copy, not saved</p>}
            <p className="text-xs text-muted">{leftToDo(r)}</p>
          </div>
          <div role="cell"><StatusChip status={r.status} /></div>
          <div role="cell">
            <VerdictChip verdict={r.verdict} />
            {r.checked_by_ai && <p className="text-xs text-muted">AI-checked</p>}
          </div>
          <div role="cell"><RatingBadge level={r.worst_rating} /></div>
          <div role="cell" className="num text-sm font-medium md:text-right">{eur0(r.total_credit)}</div>
          <div role="cell" className="text-xs text-muted md:text-right">{when(r.updated_at)}</div>
        </div>
      ))}
    </div>
  );
}
