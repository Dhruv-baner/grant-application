"use client";
import Link from "next/link";
import { useMemo, useState } from "react";
import { ClearQueue } from "@/components/ClearQueue";
import { Pipeline } from "@/components/Pipeline";
import { QueueList } from "@/components/QueueList";
import { ErrorBox, PageTitle, Skeleton } from "@/components/ui";
import { api } from "@/lib/api";
import { STATUS_LABEL } from "@/lib/format";
import { useLoad } from "@/lib/hooks";
import { savedRows } from "@/lib/queue";
import type { Status } from "@/lib/types";

type Filter = "all" | Status;
const FILTERS: Filter[] = ["all", "drafted", "reviewed", "sent"];

export default function QueuePage() {
  const { data, error, loading, reload } = useLoad((s) => api.listEnquiries(s), []);
  const [filter, setFilter] = useState<Filter>("all");
  const [query, setQuery] = useState("");
  const [seeding, setSeeding] = useState(false);
  const [seedError, setSeedError] = useState<string | null>(null);

  const counts = useMemo(() => {
    const c: Record<Filter, number> = { all: 0, drafted: 0, reviewed: 0, sent: 0 };
    for (const r of data ?? []) { c.all += 1; c[r.status] += 1; }
    return c;
  }, [data]);

  const rows = useMemo(() => {
    const q = query.trim().toLowerCase();
    return (data ?? []).filter((r) => (filter === "all" || r.status === filter) && (!q || r.company_name.toLowerCase().includes(q)));
  }, [data, filter, query]);

  async function loadSamples() {
    setSeeding(true); setSeedError(null);
    try { await api.seed(); reload(); } catch (e) { setSeedError((e as Error).message); } finally { setSeeding(false); }
  }

  return (
    <div className="space-y-10">
      <div className="space-y-2">
        <PageTitle title="Enquiries"><div className="flex flex-wrap gap-4"><Link href="/demo" className="btn-quiet">Start the demo</Link><Link href="/new" className="btn">New enquiry</Link></div></PageTitle>
        <p className="max-w-prose text-muted">Every client enquiry and where its draft stands. Open one to read the draft, see the reasoning in the margin, and sign it off.</p>
      </div>

      {loading && !data && <Skeleton />}

      {error && (
        <ErrorBox title="Cannot load the enquiries" action={<button className="btn-quiet" onClick={reload}>Try again</button>}>
          {error.message}
        </ErrorBox>
      )}

      {data && data.length === 0 && (
        <div className="space-y-4 border-t border-line pt-6">
          <h2 className="font-serif text-lg font-semibold">Nothing here yet</h2>
          <p className="max-w-prose text-muted">Start with a client enquiry, or load the samples. They are four invented companies, so you can see how it all works before you use real ones.</p>
          <div className="flex flex-wrap gap-4">
            <Link href="/demo" className="btn">Start the demo</Link>
            <Link href="/new" className="btn-quiet">New enquiry</Link>
            <button className="btn-quiet" onClick={loadSamples} disabled={seeding}>{seeding ? "Loading…" : "Load sample enquiries"}</button>
          </div>
          {seedError && <p className="err" role="alert">{seedError}</p>}
        </div>
      )}

      {data && savedRows(data).length > 0 && <Pipeline rows={savedRows(data)} />}

      {data && data.length > 0 && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div role="tablist" aria-label="Filter by status" className="flex gap-6">
              {FILTERS.map((f) => (
                <button key={f} role="tab" aria-selected={filter === f} onClick={() => setFilter(f)}
                  className={`text-sm ${filter === f ? "font-medium text-ink underline underline-offset-4" : "text-muted hover:text-ink"}`}>
                  {f === "all" ? "All" : STATUS_LABEL[f]} <span className="num">{counts[f]}</span>
                </button>
              ))}
            </div>
            <label className="sr-only" htmlFor="q">Search by company</label>
            <input id="q" type="search" className="input max-w-xs" placeholder="Search by company" value={query} onChange={(e) => setQuery(e.target.value)} />
          </div>
          {rows.length > 0
            ? <QueueList rows={rows} />
            : <p className="border-t border-ink py-10 text-muted">Nothing matches that. Clear the search, or try another status.</p>}
        </div>
      )}
      <ClearQueue onCleared={reload} />
    </div>
  );
}
