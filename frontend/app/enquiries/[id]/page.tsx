"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { AiPanel } from "@/components/AiPanel";
import { EligibilityPanel, ExportPanel, HistoryPanel, NotesChecklist } from "@/components/ReviewRail";
import { ReviewDocument } from "@/components/ReviewDocument";
import { StatusBar } from "@/components/StatusBar";
import { ErrorBox, Skeleton, StatusChip, Warning } from "@/components/ui";
import { api } from "@/lib/api";
import { countOpenPlaceholders } from "@/lib/draft";
import { when } from "@/lib/format";
import { useLoad } from "@/lib/hooks";
import type { Status } from "@/lib/types";

export default function ReviewPage() {
  const { id } = useParams<{ id: string }>();
  const enquiryId = Number(id);
  const [viewing, setViewing] = useState<number | null>(null);

  const detail = useLoad((s) => (viewing ? api.getVersion(enquiryId, viewing, s) : api.getEnquiry(enquiryId, s)), [enquiryId, viewing]);
  const versions = useLoad((s) => api.versions(enquiryId, s), [enquiryId]);
  const audit = useLoad((s) => api.audit(enquiryId, s), [enquiryId]);
  const review = useLoad((s) => api.aiReview(enquiryId, viewing ?? undefined, s), [enquiryId, viewing]);

  const reloadAll = () => { detail.reload(); versions.reload(); audit.reload(); review.reload(); };

  if (Number.isNaN(enquiryId)) return <ErrorBox title="That is not a valid enquiry">Go back to the queue and pick one from the list.</ErrorBox>;
  if (detail.error && !detail.data) {
    return (
      <ErrorBox title={detail.error.status === 404 ? "This enquiry does not exist" : "Cannot load this enquiry"}
        action={<Link href="/" className="btn-quiet">Back to the queue</Link>}>
        {detail.error.message}
      </ErrorBox>
    );
  }
  if (!detail.data) return <Skeleton lines={6} />;

  const d = detail.data;
  const latest = versions.data?.length ? versions.data[versions.data.length - 1].version : d.version;
  const isOld = viewing !== null && viewing !== latest;
  const editable = !isOld && d.status !== "sent";

  return (
    <div>
      <nav aria-label="Breadcrumb" className="flex flex-wrap items-baseline justify-between gap-4 text-sm text-muted">
        <span><Link href="/" className="hover:text-ink hover:underline">Enquiries</Link>, {d.intake.company_name}</span>
        <Link href={`/enquiries/${d.id}/schemes`} className="link">Schemes and research</Link>
      </nav>
      <div className="mt-4 flex flex-wrap items-start justify-between gap-x-10 gap-y-4">
        <div>
          <div className="flex flex-wrap items-baseline gap-4">
            <h1 className="text-xl font-semibold">{d.intake.company_name}</h1>
            <StatusChip status={d.status} />
          </div>
          <p className="num mt-2 text-sm text-muted">
            Enquiry {d.id}, version {d.version} of {latest}, {d.source === "consultant" ? "consultant edit" : d.source === "ai" ? "AI draft" : "template draft"}, updated {when(d.updated_at)}
          </p>
        </div>
        {!isOld && <StatusBar enquiryId={d.id} status={d.status} draft={d.draft} onChange={async (s: Status) => { await api.setStatus(d.id, s); reloadAll(); }} />}
      </div>

      {isOld && (
        <div className="mt-6 flex flex-wrap items-center justify-between gap-4 text-sm" role="status">
          <Warning label="Earlier version">You are looking at version {d.version}. It is read-only.</Warning>
          <button className="btn-quiet" onClick={() => setViewing(null)}>Back to the latest version</button>
        </div>
      )}

      <div className="mt-10 grid gap-10 lg:grid-cols-[minmax(0,1fr)_340px] lg:divide-x lg:divide-line">
        <ReviewDocument
          key={`${d.id}-${d.version}`} draft={d.draft} editable={editable} critic={review.data?.critic?.points ?? []}
          onSaveTitle={async (title) => { await api.editDraft(d.id, { title }); reloadAll(); }}
          onSaveSection={async (sid, patch) => { await api.editDraft(d.id, { sections: { [sid]: patch } }); reloadAll(); }}
        />
        <div className="space-y-10 lg:pl-10">
          <NotesChecklist enquiryId={d.id} notes={d.draft.notes} />
          <ExportPanel enquiryId={d.id} version={d.version} latest={latest} status={d.status} openPlaceholders={countOpenPlaceholders(d.draft)} language={d.draft.language} />
          <EligibilityPanel elig={d.eligibility} review={review.data} />
          <AiPanel enquiryId={d.id} version={d.version} latest={latest} status={d.status} language={d.draft.language}
            review={review.data ?? null} onChanged={() => { setViewing(null); reloadAll(); }} />
          {versions.data && audit.data && (
            <HistoryPanel versions={versions.data} audit={audit.data} viewing={d.version} latest={latest} onSelect={setViewing} />
          )}
        </div>
      </div>
    </div>
  );
}
