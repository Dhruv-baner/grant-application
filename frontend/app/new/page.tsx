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
      <p className="mt-2 max-w-prose text-muted">Enter what the client has told you. The panel on the right updates as you type, and the draft is built when you save.</p>
      <div className="mt-10">
        {!mounted ? <Skeleton lines={5} /> : (
          <IntakeForm
            initial={emptyForm(year)} currentYear={year} submitLabel="Create draft" showSamples
            onSubmit={async (intake, confirm) => { const d = await api.create(intake, confirm); router.push(`/enquiries/${d.id}`); }}
            onCancel={() => router.push("/")}
          />
        )}
      </div>
    </div>
  );
}
