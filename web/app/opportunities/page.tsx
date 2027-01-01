"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

import { DiscoveryPanel } from "@/components/opportunities/discovery-panel";
import { OpportunityDrawer } from "@/components/opportunities/opportunity-drawer";
import { EmptyState } from "@/components/empty-state";
import { ErrorState } from "@/components/error-state";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { StatusBadge } from "@/components/ui/status-badge";
import {
  fetchOpportunities,
  pasteOpportunity,
  type OpportunitySummary,
} from "@/lib/api/opportunities";
import { createApplication } from "@/lib/api/applications";

export default function OpportunitiesPage() {
  const [rows, setRows] = useState<OpportunitySummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [q, setQ] = useState("");
  const [minScore, setMinScore] = useState("");
  const [hideFiltered, setHideFiltered] = useState(false);
  const [drawerJobId, setDrawerJobId] = useState<string | null>(null);
  const [pasteOpen, setPasteOpen] = useState(false);
  const [pasteTitle, setPasteTitle] = useState("");
  const [pasteBody, setPasteBody] = useState("");
  const [pasteUrl, setPasteUrl] = useState("");
  const [pasteCompany, setPasteCompany] = useState("");
  const [pasteBusy, setPasteBusy] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchOpportunities({
        q: q || undefined,
        min_score: minScore ? Number(minScore) : undefined,
        include_filtered_out: !hideFiltered,
      });
      setRows(data);
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
  }, [q, minScore, hideFiltered]);

  useEffect(() => {
    void load();
  }, [load]);

  const sorted = useMemo(() => {
    return [...rows].sort((a, b) => {
      const ar = a.attention_rank ?? 9999;
      const br = b.attention_rank ?? 9999;
      return ar - br;
    });
  }, [rows]);

  const onPaste = async () => {
    if (!pasteTitle.trim()) {
      return;
    }
    setPasteBusy(true);
    try {
      const created = await pasteOpportunity({
        title: pasteTitle.trim(),
        description_text: pasteBody.trim() || undefined,
        apply_url: pasteUrl.trim() || undefined,
        company_name: pasteCompany.trim() || undefined,
      });
      setPasteOpen(false);
      setPasteTitle("");
      setPasteBody("");
      setPasteUrl("");
      setPasteCompany("");
      await load();
      setDrawerJobId(created.job_id);
    } catch (err) {
      setError(err);
    } finally {
      setPasteBusy(false);
    }
  };

  const onAddToPipeline = async (jobId: string) => {
    try {
      await createApplication(jobId);
      await load();
    } catch (err) {
      setError(err);
    }
  };

  return (
    <div>
      <PageHeader
        tourId="page-opportunities"
        title="Opportunities"
        description="Step 3: discover roles from public boards, or paste a listing. Fit is scored against verified evidence."
        actions={
          <Button type="button" onClick={() => setPasteOpen(true)}>
            Paste opportunity
          </Button>
        }
      />

      <DiscoveryPanel onChanged={load} />

      <FiltersBar
        q={q}
        setQ={setQ}
        minScore={minScore}
        setMinScore={setMinScore}
        hideFiltered={hideFiltered}
        setHideFiltered={setHideFiltered}
        onApply={() => void load()}
      />

      {error ? <ErrorState error={error} title="Could not load opportunities" /> : null}

      {!loading && !sorted.length ? (
        <EmptyState
          title="No opportunities"
          description="Add a Greenhouse, Lever, or Ashby watchlist and run discovery, or paste a listing."
        />
      ) : null}

      <ul className="divide-y divide-border rounded-lg border border-border">
        {sorted.map((row) => (
          <li key={row.job_id} className="flex flex-col gap-2 p-4 sm:flex-row sm:items-center sm:justify-between">
            <button
              type="button"
              className="text-left"
              onClick={() => setDrawerJobId(row.job_id)}
            >
              <p className="font-medium">{row.title}</p>
              <p className="text-sm text-muted-foreground">{row.company_name}</p>
              {row.filtered_out_reasons.length ? (
                <p className="mt-1 text-xs text-destructive">
                  Filtered: {row.filtered_out_reasons.map((r) => r.message).join("; ")}
                </p>
              ) : null}
            </button>
            <div className="flex flex-wrap items-center gap-2">
              {row.effective_score != null ? (
                <span className="font-mono text-sm">{Math.round(row.effective_score)}</span>
              ) : (
                <span className="text-xs text-muted-foreground">Unscored</span>
              )}
              {row.stale ? <StatusBadge status="pending" label="Stale" /> : null}
              {row.application_id ? (
                <StatusBadge status="verified" label="On pipeline" />
              ) : (
                <Button type="button" size="sm" variant="outline" onClick={() => void onAddToPipeline(row.job_id)}>
                  Add to pipeline
                </Button>
              )}
            </div>
          </li>
        ))}
      </ul>

      {pasteOpen ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <div className="max-h-[90vh] w-full max-w-lg overflow-y-auto rounded-lg border border-border bg-card p-6">
            <h2 className="text-lg font-semibold">Paste opportunity</h2>
            <PasteForm
              pasteTitle={pasteTitle}
              setPasteTitle={setPasteTitle}
              pasteCompany={pasteCompany}
              setPasteCompany={setPasteCompany}
              pasteUrl={pasteUrl}
              setPasteUrl={setPasteUrl}
              pasteBody={pasteBody}
              setPasteBody={setPasteBody}
              pasteBusy={pasteBusy}
              onCancel={() => setPasteOpen(false)}
              onSubmit={() => void onPaste()}
            />
          </div>
        </div>
      ) : null}

      {drawerJobId ? (
        <OpportunityDrawer jobId={drawerJobId} onClose={() => setDrawerJobId(null)} />
      ) : null}
    </div>
  );
}

function FiltersBar(props: {
  q: string;
  setQ: (v: string) => void;
  minScore: string;
  setMinScore: (v: string) => void;
  hideFiltered: boolean;
  setHideFiltered: (v: boolean) => void;
  onApply: () => void;
}) {
  return (
    <div className="mb-4 flex flex-wrap items-end gap-3">
      <div>
        <Label htmlFor="opp-q">Search</Label>
        <Input id="opp-q" value={props.q} onChange={(e) => props.setQ(e.target.value)} className="mt-1 w-48" />
      </div>
      <div>
        <Label htmlFor="opp-min">Min score</Label>
        <Input
          id="opp-min"
          type="number"
          min={0}
          max={100}
          value={props.minScore}
          onChange={(e) => props.setMinScore(e.target.value)}
          className="mt-1 w-24"
        />
      </div>
      <label className="flex items-center gap-2 text-sm">
        <input
          type="checkbox"
          checked={props.hideFiltered}
          onChange={(e) => props.setHideFiltered(e.target.checked)}
        />
        Hide filtered-out
      </label>
      <Button type="button" variant="outline" onClick={props.onApply}>
        Apply filters
      </Button>
    </div>
  );
}

function PasteForm({
  pasteTitle,
  setPasteTitle,
  pasteCompany,
  setPasteCompany,
  pasteUrl,
  setPasteUrl,
  pasteBody,
  setPasteBody,
  pasteBusy,
  onCancel,
  onSubmit,
}: {
  pasteTitle: string;
  setPasteTitle: (v: string) => void;
  pasteCompany: string;
  setPasteCompany: (v: string) => void;
  pasteUrl: string;
  setPasteUrl: (v: string) => void;
  pasteBody: string;
  setPasteBody: (v: string) => void;
  pasteBusy: boolean;
  onCancel: () => void;
  onSubmit: () => void;
}) {
  return (
    <div className="mt-4 space-y-3">
      <div>
        <Label htmlFor="paste-title">Title</Label>
        <Input id="paste-title" value={pasteTitle} onChange={(e) => setPasteTitle(e.target.value)} className="mt-1" />
      </div>
      <div>
        <Label htmlFor="paste-co">Company</Label>
        <Input id="paste-co" value={pasteCompany} onChange={(e) => setPasteCompany(e.target.value)} className="mt-1" />
      </div>
      <div>
        <Label htmlFor="paste-url">Apply URL (optional)</Label>
        <Input id="paste-url" value={pasteUrl} onChange={(e) => setPasteUrl(e.target.value)} className="mt-1" />
      </div>
      <div>
        <Label htmlFor="paste-body">Description</Label>
        <Textarea
          id="paste-body"
          rows={6}
          value={pasteBody}
          onChange={(e) => setPasteBody(e.target.value)}
          className="mt-1"
        />
      </div>
      <div className="flex justify-end gap-2">
        <Button type="button" variant="outline" onClick={onCancel}>
          Cancel
        </Button>
        <Button type="button" disabled={pasteBusy} onClick={onSubmit}>
          Save
        </Button>
      </div>
    </div>
  );
}