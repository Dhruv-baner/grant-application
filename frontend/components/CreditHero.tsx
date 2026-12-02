import { eur, eur0, pct } from "@/lib/format";
import type { CalcResult } from "@/lib/types";
import { StackedBar, type Part } from "./Bars";

/** The number a consultant is here for, large, and where it comes from. */
export function CreditHero({ cost }: { cost: CalcResult }) {
  const sum = (k: "personnel" | "contractors_eligible" | "depreciation") => cost.years.reduce((n, y) => n + Number(y[k]), 0);
  const parts: (Part & { share: string })[] = [
    { label: "Personnel", value: sum("personnel"), tone: "accent" as const },
    { label: "Contractors, 70% counted", value: sum("contractors_eligible"), tone: "ink" as const },
    { label: "Depreciation", value: sum("depreciation"), tone: "muted" as const },
  ].map((p) => ({ ...p, share: "" }));
  const whole = parts.reduce((n, p) => n + p.value, 0);
  const capped = cost.years.filter((y) => y.cap_applied).map((y) => y.year);
  const years = cost.years.length > 1 ? `${cost.years[0].year} to ${cost.years[cost.years.length - 1].year}` : String(cost.years[0]?.year ?? "");

  return (
    <section aria-label="Indicative tax credit" className="grid gap-10 border-y border-line py-10 lg:grid-cols-[auto_minmax(0,1fr)]">
      <div className="space-y-2">
        <p className="text-sm text-muted">Indicative tax credit, {years}</p>
        <p className="num font-serif text-hero font-medium text-accent">{eur0(cost.total_credit)}</p>
        <p className="max-w-xs text-sm text-muted">
          <span className="num">{eur(cost.total_eligible)}</span> of eligible costs at {pct(cost.rate)}. {cost.is_sme ? "Counted as an SME." : "Not an SME."}
        </p>
      </div>
      <div className="space-y-4 self-end">
        <p className="text-sm font-medium">Where the eligible costs come from</p>
        <StackedBar parts={parts} label={`Eligible costs: ${parts.map((p) => `${p.label} ${eur0(p.value)}`).join(", ")}`} />
        <ul className="grid gap-x-10 gap-y-2 text-sm sm:grid-cols-3">
          {parts.map((p) => (
            <li key={p.label}>
              <span className={`font-medium ${p.tone === "accent" ? "text-accent" : p.tone === "ink" ? "text-ink" : "text-muted"}`}>{p.label}</span>
              <span className="num block">{eur0(p.value)}{whole > 0 && <span className="text-muted">, {Math.round((p.value / whole) * 100)}%</span>}</span>
            </li>
          ))}
        </ul>
        {capped.length > 0 && <p className="text-sm"><strong className="font-semibold text-caution">Capped</strong> In {capped.join(", ")} the eligible costs reached the yearly limit of EUR 12,000,000.</p>}
      </div>
    </section>
  );
}
