import type { EligibilityResult } from "./types";

export interface EvidenceItem { criterion: string; status: "covered" | "weak" | "missing"; text: string }

/** The passages the R&D check used, one entry per distinct sentence, so the draft can highlight them where they appear. */
export function evidenceFrom(elig: EligibilityResult | null | undefined): EvidenceItem[] {
  if (!elig) return [];
  const seen = new Set<string>();
  const out: EvidenceItem[] = [];
  for (const c of elig.criteria) {
    for (const e of c.evidence) {
      if (seen.has(e.sentence)) continue;
      seen.add(e.sentence);
      out.push({ criterion: c.label, status: c.status, text: e.sentence });
    }
  }
  return out;
}
