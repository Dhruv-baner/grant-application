import { countOpenPlaceholders } from "./draft";
import type { Draft, Status } from "./types";

export interface Readiness { items: string[]; ready: boolean; sentence: string }

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

/** One sentence that says what stands between this draft and sending it. */
export function readiness(draft: Draft, status: Status, checksTotal: number, checksDone: number): Readiness {
  if (status === "sent") return { items: [], ready: true, sentence: "Sent. Nothing is left to do." };
  const items: string[] = [];
  const open = countOpenPlaceholders(draft);
  if (open > 0) items.push(plural(open, "placeholder", "placeholders"));
  const left = Math.max(0, checksTotal - checksDone);
  if (left > 0) items.push(plural(left, "check to tick", "checks to tick"));
  if (status === "drafted") items.push("not yet reviewed");
  if (items.length === 0) return { items, ready: true, sentence: "Ready to send. Nothing is left to do." };
  return { items, ready: false, sentence: `${plural(items.length, "thing", "things")} left: ${items.join(", ")}.` };
}

/** What is left on one enquiry in the queue, in a few words. The checks need ticking on its own page, so they are not counted here. */
export function leftToDo(r: { status: Status; placeholders: number; warnings: number }): string {
  if (r.status === "sent") return "Sent";
  const items: string[] = [];
  if (r.placeholders > 0) items.push(plural(r.placeholders, "placeholder", "placeholders"));
  if (r.warnings > 0) items.push(plural(r.warnings, "warning to read", "warnings to read"));
  if (r.status === "drafted") items.push("not yet reviewed");
  return items.length ? items.join(", ") : "Ready to send";
}
