"use client";
import { useParams, useRouter } from "next/navigation";
import { IntakeForm } from "@/components/IntakeForm";
import { ErrorBox, PageTitle, Skeleton } from "@/components/ui";
import { api } from "@/lib/api";
import { formFromIntake } from "@/lib/form";
import { useLoad } from "@/lib/hooks";
import { useMounted } from "@/lib/mounted";

export default function EditIntakePage() {
  const { id } = useParams<{ id: string }>();
  const enquiryId = Number(id);
  const router = useRouter();
  const mounted = useMounted();
  const year = new Date().getFullYear();
  const { data, error, loading } = useLoad((s) => api.getEnquiry(enquiryId, s), [enquiryId]);

  return (
    <div>
      <PageTitle title={data ? `Edit intake: ${data.intake.company_name}` : "Edit intake"} />
      <p className="mt-2 max-w-prose text-muted">Saving builds a new draft version from these answers. Earlier versions, including your edits, stay in the history.</p>
      <div className="mt-10">
        {error && <ErrorBox title="Cannot load this enquiry">{error.message}</ErrorBox>}
        {(loading || !mounted) && !data && !error && <Skeleton lines={5} />}
        {data && mounted && data.status === "sent" && <ErrorBox title="This enquiry is marked as sent and is locked" />}
        {data && mounted && data.status !== "sent" && (
          <IntakeForm
            initial={formFromIntake(data.intake)} currentYear={year} submitLabel="Save and rebuild draft"
            onSubmit={async (intake, confirm) => { await api.updateIntake(enquiryId, intake, confirm); router.push(`/enquiries/${enquiryId}`); }}
            onCancel={() => router.push(`/enquiries/${enquiryId}`)}
          />
        )}
      </div>
    </div>
  );
}
