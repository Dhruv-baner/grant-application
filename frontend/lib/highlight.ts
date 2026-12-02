/** Finding quoted passages inside draft text, so evidence can be highlighted where it was used. */
export interface Range { start: number; end: number }
export type SegKind = "plain" | "evidence" | "placeholder";
export interface Seg { text: string; kind: SegKind }

const MIN = 12;

/** Where `needle` sits in `text`, ignoring case and runs of whitespace. A clipped quote (ending in an ellipsis) matches as a prefix. */
export function locate(text: string, needle: string): Range | null {
  const clean = needle.replace(/[\u2026]+$/, "").replace(/^["'\u201c\u201d\u201e]+|["'\u201c\u201d\u201e]+$/g, "").replace(/\s+/g, " ").trim().toLowerCase();
  if (clean.length < MIN) return null;
  let flat = "";
  const map: number[] = [];
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (/\s/.test(ch)) {
      if (flat === "" || flat.endsWith(" ")) continue;
      flat += " "; map.push(i);
    } else { flat += ch.toLowerCase(); map.push(i); }
  }
  const at = flat.indexOf(clean);
  if (at < 0) return null;
  return { start: map[at], end: map[at + clean.length - 1] + 1 };
}

const PLACEHOLDER = /\[Consultant to confirm: [^\]]+\]/g;

/** Splits text into plain, evidence (a highlighter) and open-placeholder pieces. A placeholder wins where they overlap. */
export function segments(text: string, evidence: string[]): Seg[] {
  const kinds: SegKind[] = new Array(text.length).fill("plain");
  for (const needle of evidence) {
    const r = locate(text, needle);
    if (r) for (let i = r.start; i < r.end; i++) kinds[i] = "evidence";
  }
  for (const m of text.matchAll(PLACEHOLDER)) {
    const start = m.index ?? 0;
    for (let i = start; i < start + m[0].length; i++) kinds[i] = "placeholder";
  }
  const out: Seg[] = [];
  let from = 0;
  for (let i = 1; i <= text.length; i++) {
    if (i === text.length || kinds[i] !== kinds[from]) {
      out.push({ text: text.slice(from, i), kind: kinds[from] });
      from = i;
    }
  }
  return text.length ? out : [];
}
