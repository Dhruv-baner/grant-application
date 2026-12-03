import type { EnquirySummary } from "./types";

/** Unsaved demo copies are in the queue so they can be opened, but they are not real work and stay out of the pipeline totals. */
export const savedRows = (rows: EnquirySummary[]) => rows.filter((r) => !r.scratch);
