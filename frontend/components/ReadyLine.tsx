import { readiness } from "@/lib/ready";
import type { Draft, Status } from "@/lib/types";

/** One sentence: what is left before this can be sent. */
export function ReadyLine({ draft, status, checksTotal, checksDone }: { draft: Draft; status: Status; checksTotal: number; checksDone: number }) {
  const r = readiness(draft, status, checksTotal, checksDone);
  return <p className={`text-sm font-medium ${r.ready ? "text-ink" : "text-caution"}`} role="status">{r.sentence}</p>;
}
