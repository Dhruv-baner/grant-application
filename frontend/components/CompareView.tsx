import { changeShare, diffWords, type Op } from "@/lib/diff";
import { eur0 } from "@/lib/format";
import type { EnquiryDetail } from "@/lib/types";

const textOf = (d: EnquiryDetail, id: string) => {
  const s = d.draft.sections.find((x) => x.id === id);
  return s ? [s.text, ...s.bullets.map((b) => `- ${b}`)].join("\n\n") : "";
};

/** The old text with what was taken out struck through, beside the new text with what was added underlined. */
function Side({ ops, side }: { ops: Op[]; side: "a" | "b" }) {
  return (
    <p className="whitespace-pre-line font-serif text-base">
      {ops.map((o, i) => o.kind === "same" ? <span key={i}>{o.text} </span>
        : o.kind === "del" ? (side === "a" ? <del key={i} className="text-muted">{o.text} </del> : null)
        : side === "b" ? <ins key={i} className="font-semibold underline underline-offset-4">{o.text} </ins> : null)}
    </p>
  );
}

export function CompareView({ a, b }: { a: EnquiryDetail; b: EnquiryDetail }) {
  const rows = [
    { id: "title", heading: "Title", from: a.draft.title, to: b.draft.title },
    ...b.draft.sections.map((s) => ({ id: s.id, heading: s.heading, from: textOf(a, s.id), to: textOf(b, s.id) })),
  ];
  const sameFigures = a.cost.total_credit === b.cost.total_credit && a.cost.total_eligible === b.cost.total_eligible;
  return (
    <div className="space-y-10">
      <p className="max-w-prose text-sm text-muted">
        On the left, version {a.version} with the words taken out struck through. On the right, version {b.version} with the words added underlined.
        {" "}{sameFigures ? `The figures are the same in both (${eur0(b.cost.total_credit)} credit).` : `The figures differ: ${eur0(a.cost.total_credit)} against ${eur0(b.cost.total_credit)}.`}
      </p>
      {rows.map((r) => {
        const ops = diffWords(r.from, r.to);
        const share = changeShare(ops);
        return (
          <section key={r.id} className="space-y-4 border-t border-line pt-6" aria-label={r.heading}>
            <div className="flex flex-wrap items-baseline justify-between gap-4">
              <h2 className="font-serif text-lg font-semibold">{r.heading}</h2>
              <p className="text-sm text-muted">{share === 0 ? "No change" : `${Math.round(share * 100)}% of the words changed`}</p>
            </div>
            {share === 0 ? <p className="font-serif text-base text-muted">{r.to || "Empty in both versions."}</p> : (
              <div className="grid gap-10 lg:grid-cols-2">
                <div><p className="mb-2 text-xs text-muted">Version {a.version}</p><Side ops={ops} side="a" /></div>
                <div><p className="mb-2 text-xs text-muted">Version {b.version}</p><Side ops={ops} side="b" /></div>
              </div>
            )}
          </section>
        );
      })}
    </div>
  );
}
