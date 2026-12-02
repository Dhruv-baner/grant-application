"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { ResearchPanel } from "@/components/ResearchPanel";
import { CompareTable, MatchBlock, NetherlandsChoice } from "@/components/SchemesPanel";
import { ErrorBox, PageTitle, Skeleton } from "@/components/ui";
import { api } from "@/lib/api";
import { useLoad } from "@/lib/hooks";

export default function SchemesPage() {
  const { id } = useParams<{ id: string }>();
  const enquiryId = Number(id);
  const [nl, setNl] = useState<boolean | null>(null);
  const detail = useLoad((s) => api.getEnquiry(enquiryId, s), [enquiryId]);
  const match = useLoad((s) => api.matchSchemes(enquiryId, nl, s), [enquiryId, nl]);
  const list = useLoad((s) => api.schemes(s), []);

  if (Number.isNaN(enquiryId)) return <ErrorBox title="That is not a valid enquiry" />;
  if (detail.error) return <ErrorBox title="Cannot load this enquiry" action={<Link href="/" className="btn-quiet">Back to the queue</Link>}>{detail.error.message}</ErrorBox>;
  if (!detail.data) return <Skeleton />;
  const sources = Object.fromEntries((list.data?.schemes ?? []).map((s) => [s.id, s.sources]));

  return (
    <div className="space-y-10">
      <nav aria-label="Breadcrumb" className="text-sm text-muted"><Link href="/" className="hover:text-ink hover:underline">Enquiries</Link>, <Link href={`/enquiries/${enquiryId}`} className="hover:text-ink hover:underline">{detail.data.intake.company_name}</Link></nav>
      <div className="space-y-2">
        <PageTitle title="Schemes and research" />
        <p className="max-w-prose text-muted">Which funding schemes might fit {detail.data.intake.company_name}, what the Dutch scheme would mean for a company with a Dutch presence, and what is publicly known about the company.</p>
      </div>

      <section className="space-y-6" aria-label="Schemes">
        <NetherlandsChoice value={match.data ? match.data.netherlands : nl} from={match.data?.netherlands_from ?? "unknown"} onChange={setNl} />
        {match.error && <ErrorBox title="Cannot match the schemes">{match.error.message}</ErrorBox>}
        {match.data && (
          <>
            <p className="text-xs text-muted">The German answer uses the {match.data.final_basis === "ai" ? "combined rules and AI check" : "rule-based check"} of the project text.</p>
            {match.data.matches.map((m) => <MatchBlock key={m.scheme_id} m={m} />)}
          </>
        )}
      </section>

      {(match.data ?? list.data) && (
        <section className="space-y-4 border-t border-line pt-6" aria-label="Comparison">
          <h2 className="text-lg font-semibold">The two schemes side by side</h2>
          <p className="max-w-prose text-sm text-muted">The Dutch figures are indicative. They were read from the RVO and CBS pages on the date shown and are set again each year.</p>
          <CompareTable comparison={(match.data ?? list.data)!.comparison} sources={sources} />
        </section>
      )}

      <ResearchPanel enquiryId={enquiryId} onChanged={match.reload} />
    </div>
  );
}
