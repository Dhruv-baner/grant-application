/** A word-level comparison of two texts, for the side-by-side view of two versions. */
export type OpKind = "same" | "add" | "del";
export interface Op { kind: OpKind; text: string }

const LIMIT = 4_000_000;      // cells in the comparison table. Beyond this the two texts are shown as wholly replaced.

const words = (s: string) => s.split(/\s+/).filter(Boolean);

export function diffWords(a: string, b: string): Op[] {
  const x = words(a), y = words(b);
  if (!x.length && !y.length) return [];
  if ((x.length + 1) * (y.length + 1) > LIMIT) {
    return [...(x.length ? [{ kind: "del" as const, text: x.join(" ") }] : []), ...(y.length ? [{ kind: "add" as const, text: y.join(" ") }] : [])];
  }
  const w = y.length + 1;
  const t = new Uint32Array((x.length + 1) * w);
  for (let i = x.length - 1; i >= 0; i--)
    for (let j = y.length - 1; j >= 0; j--)
      t[i * w + j] = x[i] === y[j] ? t[(i + 1) * w + j + 1] + 1 : Math.max(t[(i + 1) * w + j], t[i * w + j + 1]);
  const ops: Op[] = [];
  const push = (kind: OpKind, text: string) => {
    const last = ops[ops.length - 1];
    if (last && last.kind === kind) last.text += " " + text; else ops.push({ kind, text });
  };
  let i = 0, j = 0;
  while (i < x.length && j < y.length) {
    if (x[i] === y[j]) { push("same", x[i]); i++; j++; }
    else if (t[(i + 1) * w + j] >= t[i * w + j + 1]) { push("del", x[i]); i++; }
    else { push("add", y[j]); j++; }
  }
  while (i < x.length) push("del", x[i++]);
  while (j < y.length) push("add", y[j++]);
  return ops;
}

/** How much changed: the share of the longer text's words that were added or removed. 0 means identical. */
export function changeShare(ops: Op[]): number {
  const count = (k: OpKind) => ops.filter((o) => o.kind === k).reduce((n, o) => n + words(o.text).length, 0);
  const same = count("same");
  const total = same + count("add") + count("del");
  return total ? (count("add") + count("del")) / total : 0;
}
