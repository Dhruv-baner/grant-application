import type { Draft } from "./types";

/** How many [Consultant to confirm: ...] items are still open, including a missing title. */
export function countOpenPlaceholders(draft: Draft): number {
  return draft.sections.reduce((n, s) => n + s.placeholders.length, 0) + (draft.title_is_placeholder ? 1 : 0);
}
