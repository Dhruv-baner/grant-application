"use client";
import { useRouter } from "next/navigation";
import { IntakeForm } from "@/components/IntakeForm";
import { PageTitle, Skeleton } from "@/components/ui";
import { api } from "@/lib/api";
import { emptyForm } from "@/lib/form";
import { useMounted } from "@/lib/mounted";

export default function NewEnquiryPage() {
  const router = useRouter();
  const mounted = useMounted();
  const year = new Date().getFullYear();

  return (
    <div>
      <PageTitle title="New enquiry" />
      <p className="mt-2 max-w-prose text-muted">Tell Margin what the client has said. Start from their email or a document if you have one, or type it in. The panel on the right keeps the credit and the R&D check up to date as you go.</p>
      <div className="mt-10">
        {!mounted ? <Skeleton lines={5} /> : (
          <IntakeForm
            initial={emptyForm(year)} currentYear={year} submitLabel="Create draft" showSamples readDocuments
            onSubmit={async (intake, confirm) => { const d = await api.create(intake, confirm); router.push(`/enquiries/${d.id}`); }}
            onCancel={() => router.push("/")}
          />
        )}
      </div>
    </div>
  );
}
