import { eur0, STATUS_LABEL } from "@/lib/format";
import type { EnquirySummary, Status } from "@/lib/types";
import { StackedBar, type Part } from "./Bars";

const ORDER: Status[] = ["drafted", "reviewed", "sent"];
const TONE = { drafted: "muted", reviewed: "ink", sent: "accent" } as const;

/** What a manager wants to know: how much is in the pipe, where it stands, and what is holding it up. */
export function Pipeline({ rows }: { rows: EnquirySummary[] }) {
  const by = (s: Status) => rows.filter((r) => r.status === s);
  const credit = (list: EnquirySummary[]) => list.reduce((n, r) => n + Number(r.total_credit), 0);
  const counts: Part[] = ORDER.map((s) => ({ label: STATUS_LABEL[s], value: by(s).length, tone: TONE[s] }));
  const money: Part[] = ORDER.map((s) => ({ label: STATUS_LABEL[s], value: credit(by(s)), tone: TONE[s] }));
  const open = rows.filter((r) => r.status !== "sent");
  const placeholders = open.reduce((n, r) => n + r.placeholders, 0);
  const warnings = open.reduce((n, r) => n + r.warnings, 0);
  const unreviewed = by("drafted").length;
  const stuck = [
    unreviewed && `${unreviewed} not yet reviewed`,
    placeholders && `${placeholders} placeholder${placeholders === 1 ? "" : "s"} still open`,
    warnings && `${warnings} warning${warnings === 1 ? "" : "s"} to read`,
  ].filter(Boolean) as string[];

  return (
    <section aria-label="Pipeline" className="grid gap-10 border-y border-line py-10 lg:grid-cols-[auto_minmax(0,1fr)]">
      <div className="space-y-2">
        <p className="text-sm text-muted">Indicative credit across {rows.length} enquir{rows.length === 1 ? "y" : "ies"}</p>
        <p className="num font-serif text-hero font-medium text-accent">{eur0(credit(rows))}</p>
        <p className="max-w-xs text-sm text-muted">{eur0(credit(by("sent")))} already sent, {eur0(credit(open))} still to get out.</p>
      </div>
      <div className="space-y-6 self-end">
        <div className="space-y-2">
          <p className="text-sm font-medium">Where the enquiries stand</p>
          <StackedBar parts={counts} label={`Enquiries by status: ${counts.map((p) => `${p.value} ${p.label}`).join(", ")}`} />
          <ul className="flex flex-wrap gap-x-10 gap-y-1 text-sm">{counts.map((p) => <li key={p.label}><span className="num font-medium">{p.value}</span> {p.label.toLowerCase()}</li>)}</ul>
        </div>
        <div className="space-y-2">
          <p className="text-sm font-medium">Where the money stands</p>
          <StackedBar parts={money} label={`Credit by status: ${money.map((p) => `${eur0(p.value)} ${p.label}`).join(", ")}`} />
          <ul className="flex flex-wrap gap-x-10 gap-y-1 text-sm">{money.map((p) => <li key={p.label}><span className="num font-medium">{eur0(p.value)}</span> {p.label.toLowerCase()}</li>)}</ul>
        </div>
        <p className="text-sm">{stuck.length ? <><strong className="font-semibold text-caution">Holding things up</strong> {stuck.join(", ")}.</> : <strong className="font-semibold">Nothing is holding anything up.</strong>}</p>
      </div>
    </section>
  );
}
