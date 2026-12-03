"use client";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { AiPanel } from "@/components/AiPanel";
import { CreditHero } from "@/components/CreditHero";
import { ReadyLine } from "@/components/ReadyLine";
import { ScratchBar } from "@/components/ScratchBar";
import { EligibilityPanel, ExportPanel, HistoryPanel, NotesChecklist } from "@/components/ReviewRail";
import { ReviewDocument } from "@/components/ReviewDocument";
import { StatusBar } from "@/components/StatusBar";
import { UsefulMarks } from "@/components/UsefulMarks";
import { WhatIfPanel } from "@/components/WhatIf";
import { ErrorBox, Skeleton, StatusChip, Warning } from "@/components/ui";
import { api } from "@/lib/api";
import { useChecks } from "@/lib/checks";
import { countOpenPlaceholders } from "@/lib/draft";
import { evidenceFrom } from "@/lib/evidence";
import { when } from "@/lib/format";
import { useLoad } from "@/lib/hooks";
import type { FeedbackTarget, Status } from "@/lib/types";

export default function ReviewPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const enquiryId = Number(id);
  const [viewing, setViewing] = useState<number | null>(null);
  const [mine, setMine] = useState<Record<string, boolean> | null>(null);

  const detail = useLoad((s) => (viewing ? api.getVersion(enquiryId, viewing, s) : api.getEnquiry(enquiryId, s)), [enquiryId, viewing]);
  const versions = useLoad((s) => api.versions(enquiryId, s), [enquiryId]);
  const audit = useLoad((s) => api.audit(enquiryId, s), [enquiryId]);
  const review = useLoad((s) => api.aiReview(enquiryId, viewing ?? undefined, s), [enquiryId, viewing]);
  const loadedVotes = useLoad((s) => api.feedback(enquiryId, viewing ?? undefined, s), [enquiryId, viewing]);
  const checks = useChecks(enquiryId);
  const shownVersion = detail.data?.version;
  useEffect(() => { setMine(null); }, [shownVersion, enquiryId]);

  const reloadAll = () => { detail.reload(); versions.reload(); audit.reload(); review.reload(); loadedVotes.reload(); };

  if (Number.isNaN(enquiryId)) return <ErrorBox title="That is not a valid enquiry">Go back to the queue and pick one from the list.</ErrorBox>;
  if (detail.error && !detail.data) {
    return (
      <ErrorBox title={detail.error.status === 404 ? "This enquiry does not exist" : "Cannot load this enquiry"}
        action={<Link href="/" className="btn-quiet">Back to the queue</Link>}>
        {detail.error.message}
      </ErrorBox>
    );
  }
  if (!detail.data) return <Skeleton />;

  const d = detail.data;
  const latest = versions.data?.length ? versions.data[versions.data.length - 1].version : d.version;
  const isOld = viewing !== null && viewing !== latest;
  const editable = !isOld && d.status !== "sent";
  const votes = mine ?? loadedVotes.data?.votes ?? {};
  const vote = (key: string, useful: boolean | null) => {
    const [target, ...rest] = key.split(":");
    const next = { ...votes };
    if (useful === null) delete next[key]; else next[key] = useful;
    setMine(next);                                                             // show it at once, then confirm with the server
    api.vote(enquiryId, d.version, target as FeedbackTarget, rest.join(":"), useful).then((r) => setMine(r.votes)).catch(() => setMine(null));
  };
  const shown = review.data ? review.data.final.final : d.eligibility;
  const checkNotes = d.draft.notes.filter((n) => n.severity === "check");
  const ticked = checkNotes.filter((n) => checks.done.includes(n.text)).length;
  const aiVersion = d.source === "ai" ? (d.draft.language === "de" ? "translation" : "rewrite") : null;

  return (
    <div className="space-y-10">
      <div>
        <nav aria-label="Breadcrumb" className="flex flex-wrap items-baseline justify-between gap-4 text-sm text-muted">
          <span><Link href="/" className="hover:text-ink hover:underline">Enquiries</Link>, {d.intake.company_name}</span>
          <span className="flex gap-6">
            {latest > 1 && <Link href={`/enquiries/${d.id}/compare/${latest - 1}/${latest}`} className="link">Compare versions</Link>}
            <Link href={`/enquiries/${d.id}/schemes`} className="link">Schemes and research</Link>
          </span>
        </nav>
        <div className="mt-4 flex flex-wrap items-start justify-between gap-x-10 gap-y-4">
          <div className="space-y-2">
            <div className="flex flex-wrap items-baseline gap-4">
              <h1 className="font-serif text-xl font-semibold">{d.intake.company_name}</h1>
              <StatusChip status={d.status} />
            </div>
            <p className="num text-sm text-muted">
              Enquiry {d.id}, version {d.version} of {latest}, {d.source === "consultant" ? "consultant edit" : d.source === "ai" ? "AI draft" : "template draft"}, updated {when(d.updated_at)}
            </p>
            {!isOld && <ReadyLine draft={d.draft} status={d.status} checksTotal={checkNotes.length} checksDone={ticked} />}
            {aiVersion && <UsefulMarks markKey={`${aiVersion}:${d.version}`} votes={votes} onVote={vote} question={`Was this ${aiVersion === "rewrite" ? "rewrite" : "translation"} useful?`} />}
          </div>
          {!isOld && <StatusBar enquiryId={d.id} status={d.status} draft={d.draft} onChange={async (s: Status) => { await api.setStatus(d.id, s); reloadAll(); }} />}
        </div>
      </div>

      {isOld && (
        <div className="flex flex-wrap items-center justify-between gap-4 text-sm" role="status">
          <Warning label="Earlier version">You are looking at version {d.version}. It is read-only.</Warning>
          <button className="btn-quiet" onClick={() => setViewing(null)}>Back to the latest version</button>
        </div>
      )}

      {d.scratch && <ScratchBar enquiryId={d.id} onSaved={reloadAll} onDiscarded={() => router.push("/")} />}

      <CreditHero cost={d.cost} />

      <div className="grid gap-10 xl:grid-cols-[minmax(0,1fr)_300px] xl:divide-x xl:divide-line">
        <ReviewDocument
          key={`${d.id}-${d.version}`} draft={d.draft} editable={editable} critic={review.data?.critic?.points ?? []}
          evidence={evidenceFrom(shown)} votes={votes} onVote={vote}
          onSaveTitle={async (title) => { await api.editDraft(d.id, { title }); reloadAll(); }}
          onSaveSection={async (sid, patch) => { await api.editDraft(d.id, { sections: { [sid]: patch } }); reloadAll(); }}
        />
        <div className="space-y-10 xl:pl-10">
          <NotesChecklist notes={d.draft.notes} done={checks.done} onToggle={checks.toggle} />
          <ExportPanel enquiryId={d.id} version={d.version} latest={latest} status={d.status} openPlaceholders={countOpenPlaceholders(d.draft)} language={d.draft.language} />
          <EligibilityPanel elig={d.eligibility} review={review.data} votes={votes} onVote={vote} />
          <AiPanel enquiryId={d.id} version={d.version} latest={latest} status={d.status} language={d.draft.language}
            review={review.data ?? null} votes={votes} onVote={vote} onChanged={() => { setViewing(null); reloadAll(); }} />
          <WhatIfPanel intake={d.intake} saved={d.cost} />
          {versions.data && audit.data && (
            <HistoryPanel enquiryId={d.id} versions={versions.data} audit={audit.data} viewing={d.version} latest={latest} onSelect={setViewing} />
          )}
        </div>
      </div>
    </div>
  );
}
