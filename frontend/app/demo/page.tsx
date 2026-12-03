"use client";
import { useRouter } from "next/navigation";
import { IntakeForm } from "@/components/IntakeForm";
import { PageTitle, Skeleton } from "@/components/ui";
import { api } from "@/lib/api";
import { useMounted } from "@/lib/mounted";
import { SAMPLES } from "@/lib/samples";

export default function DemoPage() {
  const router = useRouter();
  const mounted = useMounted();
  const year = new Date().getFullYear();
  const musterfeld = SAMPLES.find((s) => s.id === "musterfeld")!;

  return (
    <div>
      <PageTitle title="Demo" />
      <p className="mt-2 max-w-prose text-muted">
        This is the sample enquiry from the brief, filled in and ready to go. Watch the panel on the right while you look it over, then create the draft.
        What you create here is a demo copy: it stays unsaved until you press Save, and it disappears by itself after a few hours.
        The buttons under "Fill in a sample" switch to the routine example, for contrast.
      </p>
      <div className="mt-10">
        {!mounted ? <Skeleton lines={5} /> : (
          <IntakeForm
            initial={musterfeld.form(year)} currentYear={year} submitLabel="Create the demo draft" showSamples readDocuments
            onSubmit={async (intake, confirm) => { const d = await api.create(intake, confirm, true); router.push(`/enquiries/${d.id}`); }}
            onCancel={() => router.push("/")}
          />
        )}
      </div>
    </div>
  );
}
