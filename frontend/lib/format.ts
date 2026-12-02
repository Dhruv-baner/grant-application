import type { RatingLevel, Status, Verdict } from "./types";

const eurFmt = new Intl.NumberFormat("en-GB", { style: "currency", currency: "EUR" });
const eur0Fmt = new Intl.NumberFormat("en-GB", { style: "currency", currency: "EUR", maximumFractionDigits: 0 });

export function eur(value: string | number): string {
  const n = Number(value);
  return Number.isFinite(n) ? eurFmt.format(n) : "n/a";
}
export function eur0(value: string | number): string {
  const n = Number(value);
  return Number.isFinite(n) ? eur0Fmt.format(n) : "n/a";
}
export function pct(rate: string): string {
  const n = Number(rate) * 100;
  return Number.isFinite(n) ? `${Math.round(n * 100) / 100}%` : "n/a";
}
export function when(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "n/a";
  return d.toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}

export const VERDICT_LABEL: Record<Verdict, string> = {
  likely_rd: "Likely R&D", borderline: "Borderline", unlikely: "Unlikely", needs_info: "Needs info", not_eligible: "Not eligible",
};
export const RATING_LABEL: Record<RatingLevel, string> = { strong: "Strong", needs_review: "Needs review", weak: "Weak" };
export const SCHEME_VERDICT: Record<string, string> = {
  likely_fit: "Likely fit", possible: "Possible", unlikely: "Unlikely", needs_info: "Needs information", not_applicable: "Does not apply",
};
export const STATUS_LABEL: Record<Status, string> = { drafted: "Drafted", reviewed: "Reviewed", sent: "Sent" };

export interface Segment { text: string; hit: boolean }

/** Splits text so [Consultant to confirm: ...] placeholders can be highlighted. */
export function splitPlaceholders(text: string): Segment[] {
  const out: Segment[] = [];
  const re = /\[Consultant to confirm: [^\]]+\]/g;
  let last = 0;
  for (const m of text.matchAll(re)) {
    const at = m.index ?? 0;
    if (at > last) out.push({ text: text.slice(last, at), hit: false });
    out.push({ text: m[0], hit: true });
    last = at + m[0].length;
  }
  if (last < text.length) out.push({ text: text.slice(last), hit: false });
  return out;
}

/** Splits a sentence around the phrase that matched, so it can be marked. Case-insensitive, first match only. */
export function splitAround(sentence: string, phrase: string): Segment[] {
  const i = phrase ? sentence.toLowerCase().indexOf(phrase.toLowerCase()) : -1;
  if (i < 0) return [{ text: sentence, hit: false }];
  return [
    { text: sentence.slice(0, i), hit: false },
    { text: sentence.slice(i, i + phrase.length), hit: true },
    { text: sentence.slice(i + phrase.length), hit: false },
  ].filter((s) => s.text);
}

const KNOWN_LABELS = ["Open technical question", "What is new", "Project goal", "About the company",
  "Offene technische Frage", "Neuheit", "Projektziel", "Über das Unternehmen"];

/** "Open technical question: Nobody knows" -> ["Open technical question:", "Nobody knows"]. Only the template's own labels count. */
export function splitLabel(paragraph: string): [string | null, string] {
  for (const label of KNOWN_LABELS) {
    if (paragraph.startsWith(`${label}: `)) return [`${label}:`, paragraph.slice(label.length + 2)];
  }
  return [null, paragraph];
}
