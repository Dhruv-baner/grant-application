"use client";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { CompareView } from "@/components/CompareView";
import { ErrorBox, PageTitle, Skeleton } from "@/components/ui";
import { api } from "@/lib/api";
import { useLoad } from "@/lib/hooks";

export default function ComparePage() {
  const { id, a, b } = useParams<{ id: string; a: string; b: string }>();
  const enquiryId = Number(id), va = Number(a), vb = Number(b);
  const router = useRouter();
  const versions = useLoad((s) => api.versions(enquiryId, s), [enquiryId]);
  const left = useLoad((s) => api.getVersion(enquiryId, va, s), [enquiryId, va]);
  const right = useLoad((s) => api.getVersion(enquiryId, vb, s), [enquiryId, vb]);
  const [pick, setPick] = useState<{ a?: number; b?: number }>({});

  if ([enquiryId, va, vb].some(Number.isNaN)) return <ErrorBox title="That is not a valid comparison" />;
  const error = left.error ?? right.error;
  if (error) return <ErrorBox title="Cannot load these versions" action={<Link href={`/enquiries/${enquiryId}`} className="btn-quiet">Back to the draft</Link>}>{error.message}</ErrorBox>;
  const options = versions.data ?? [];
  const na = pick.a ?? va, nb = pick.b ?? vb;

  return (
    <div className="space-y-10">
      <nav aria-label="Breadcrumb" className="text-sm text-muted"><Link href={`/enquiries/${enquiryId}`} className="hover:text-ink hover:underline">Back to the draft</Link></nav>
      <PageTitle title="Compare versions" />
      <div className="flex flex-wrap items-end gap-4">
        {(["a", "b"] as const).map((k) => (
          <div key={k}>
            <label htmlFor={`v-${k}`} className="label font-normal">{k === "a" ? "Older version" : "Newer version"}</label>
            <select id={`v-${k}`} className="input mt-1 w-40" value={k === "a" ? na : nb} onChange={(e) => setPick((p) => ({ ...p, [k]: Number(e.target.value) }))}>
              {options.map((v) => <option key={v.version} value={v.version}>Version {v.version}</option>)}
            </select>
          </div>
        ))}
        <button className="btn-quiet" disabled={na === va && nb === vb} onClick={() => router.push(`/enquiries/${enquiryId}/compare/${na}/${nb}`)}>Compare</button>
      </div>
      {(left.loading || right.loading) && !(left.data && right.data) && <Skeleton />}
      {left.data && right.data && <CompareView a={left.data} b={right.data} />}
    </div>
  );
}
