import type { Health } from "./types";

/** The words in the corner of every page. */
export function aiStatus(health: Health | null | undefined, offline: boolean, loading: boolean): string {
  if (offline) return "Backend offline";
  if (loading || !health) return "Checking backend";
  return health.ai_enabled ? "AI enabled" : "AI disabled";
}
