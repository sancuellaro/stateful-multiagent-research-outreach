"use client";

import Link from "next/link";
import { useCallback, useEffect, useState, type ReactNode } from "react";

import { EmptyState } from "@/components/empty-state";
import { ErrorState } from "@/components/error-state";
import { ApiError } from "@/lib/api/errors";
import { CardSkeleton } from "@/components/loading-skeleton";
import { Button } from "@/components/ui/button";
import { StatusBadge } from "@/components/ui/status-badge";
import { Textarea } from "@/components/ui/textarea";
import {
  addApplicationNote,
  createApplication,
  fetchApplication,
} from "@/lib/api/applications";
import { fetchOpportunity, type OpportunitySummary } from "@/lib/api/opportunities";
import {
  abortRun,
  createResearchRunForJob,
  fetchRunState,
  type SafeRunState,
} from "@/lib/api/runs";
import { useAgentTimeline } from "@/lib/hooks/use-agent-timeline";
import { formatStatusLabel } from "@/lib/pipeline/columns";
import { cn } from "@/lib/utils";

const TABS = [
  "Overview",
  "Fit matrix",
  "Company brief",
  "Document",
  "Outreach",
  "Notes",
  "Timeline",
] as const;

type TabId = (typeof TABS)[number];

function runStorageKey(jobId: string) {
  return `rop-active-run-${jobId}`;
}

function ExternalLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" className="text-accent underline">
      {children}
    </a>
  );
}

export function OpportunityDrawer({
  jobId,
  onClose,
}: {
  jobId: string;
  onClose: () => void;
}) {
  const [tab, setTab] = useState<TabId>("Overview");
  const [opp, setOpp] = useState<OpportunitySummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [runId, setRunId] = useState<string | null>(null);
  const [runState, setRunState] = useState<SafeRunState | null>(null);
  const [runBusy, setRunBusy] = useState(false);
  const [noteText, setNoteText] = useState("");
  const { entries, connected, paused, error: streamError, payloadLabel } = useAgentTimeline(runId);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const row = await fetchOpportunity(jobId);
      setOpp(row);
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
  }, [jobId]);

  useEffect(() => {
    void refresh();
    const stored = localStorage.getItem(runStorageKey(jobId));
    if (stored) {
      setRunId(stored);
    }
  }, [jobId, refresh]);

  useEffect(() => {
    if (!runId) {
      setRunState(null);
      return;
    }
    void fetchRunState(runId)
      .then((s) => setRunState(s))
      .catch(() => setRunState(null));
  }, [runId, entries.length]);

  const onRunAgents = async () => {
    if (!opp) {
      return;
    }
    setRunBusy(true);
    try {
      const desc = [opp.title, opp.description_preview].filter(Boolean).join("\n");
      const run = await createResearchRunForJob(jobId, desc, opp.company_name || opp.title);
      setRunId(run.id);
      localStorage.setItem(runStorageKey(jobId), run.id);
      setTab("Timeline");
    } catch (err) {
      setError(err);
    } finally {
      setRunBusy(false);
    }
  };

  const onAbort = async () => {
    if (!runId) {
      return;
    }
    setRunBusy(true);
    try {
      await abortRun(runId);
    } finally {
      setRunBusy(false);
    }
  };

  const onAddNote = async () => {
    if (!noteText.trim()) {
      return;
    }
    let applicationId = opp?.application_id;
    if (!applicationId) {
      const created = await createApplication(jobId);
      applicationId = created.id;
    }
    const app = await fetchApplication(applicationId);
    await addApplicationNote(applicationId, noteText.trim(), app.version);
    setNoteText("");
    await refresh();
  };

  return (
    <div
      className={cn(
        "fixed inset-0 z-50 flex justify-end bg-black/40",
        "max-md:items-stretch",
      )}
      role="dialog"
      aria-modal
    >
      <div
        className={cn(
          "flex h-full w-full max-w-2xl flex-col border-l border-border bg-card shadow-lg",
          "max-md:max-w-none max-md:border-0",
        )}
      >
        <header className="flex items-start justify-between gap-3 border-b border-border px-4 py-4">
          <div>
            {loading ? (
              <p className="text-sm text-muted-foreground">Loading…</p>
            ) : opp ? (
              <>
                <h2 className="text-lg font-semibold">{opp.title}</h2>
                <p className="text-sm text-muted-foreground">{opp.company_name}</p>
              </>
            ) : null}
          </div>
          <div className="flex shrink-0 gap-2">
            <Button type="button" size="sm" disabled={runBusy} onClick={() => void onRunAgents()}>
              Run agents
            </Button>
            <Button type="button" size="sm" variant="outline" onClick={onClose}>
              Close
            </Button>
          </div>
        </header>

        <nav className="flex gap-1 overflow-x-auto border-b border-border px-2 py-2">
          {TABS.map((t) => (
            <button
              key={t}
              type="button"
              className={cn(
                "shrink-0 rounded-md px-3 py-1.5 text-xs font-medium",
                tab === t ? "bg-muted text-foreground" : "text-muted-foreground hover:bg-muted/60",
              )}
              onClick={() => setTab(t)}
            >
              {t}
            </button>
          ))}
        </nav>

        <div className="flex-1 overflow-y-auto p-4">
          {error ? (
            <ErrorState
              error={error}
              title={
                error instanceof ApiError && error.status === 429
                  ? "Research run limit reached"
                  : "Could not load opportunity"
              }
            />
          ) : null}
          {loading ? <CardSkeleton /> : null}

          {!loading && opp && tab === "Overview" ? (
            <OverviewPanel opp={opp} />
          ) : null}

          {!loading && opp && tab === "Fit matrix" ? (
            <FitMatrix matrix={opp.role_fit_matrix} runMatrix={runState?.role_fit_matrix} />
          ) : null}

          {!loading && tab === "Company brief" ? (
            <CompanyBriefPanel brief={runState?.company_brief} runId={runId} />
          ) : null}

          {!loading && opp && tab === "Document" ? (
            <EmptyState
              title="Document Studio"
              description="Open tailored CV versions for this opportunity."
              action={
                <Button asChild>
                  <Link href={`/studio/${opp.job_id}`}>Open studio</Link>
                </Button>
              }
            />
          ) : null}

          {!loading && tab === "Outreach" ? (
            <OutreachPanel state={runState} />
          ) : null}

          {!loading && opp && tab === "Notes" ? (
            <NotesPanel opp={opp} noteText={noteText} setNoteText={setNoteText} onSave={() => void onAddNote()} />
          ) : null}

          {!loading && tab === "Timeline" ? (
            <TimelinePanel
              entries={entries}
              connected={connected}
              paused={paused}
              streamError={streamError}
              payloadLabel={payloadLabel}
              runId={runId}
              onAbort={() => void onAbort()}
              runBusy={runBusy}
            />
          ) : null}
        </div>
      </div>
    </div>
  );
}

function OverviewPanel({ opp }: { opp: OpportunitySummary }) {
  return (
    <div className="space-y-4 text-sm">
      {opp.effective_score != null ? (
        <p>
          Score: <strong>{Math.round(opp.effective_score)}</strong>
          {opp.stale ? (
            <StatusBadge status="pending" className="ml-2" label="Stale score" />
          ) : null}
        </p>
      ) : (
        <p className="text-muted-foreground">Not scored yet.</p>
      )}
      {opp.application_status ? (
        <p>
          Pipeline: <strong>{formatStatusLabel(opp.application_status)}</strong>
        </p>
      ) : (
        <p className="text-muted-foreground">Not on the pipeline board yet.</p>
      )}
      {opp.location ? <p>{opp.location}</p> : null}
      {opp.apply_url ? (
        <p>
          Apply: <ExternalLink href={opp.apply_url}>View posting</ExternalLink>
        </p>
      ) : null}
      {opp.filtered_out_reasons.length ? (
        <FilteredReasonsList reasons={opp.filtered_out_reasons} />
      ) : null}
      {opp.description_preview ? (
        <p className="text-muted-foreground">{opp.description_preview}…</p>
      ) : null}
    </div>
  );
}

function FilteredReasonsList({ reasons }: { reasons: { code: string; message: string }[] }) {
  return (
    <div>
      <p className="font-medium">Filter flags</p>
      <ul className="mt-1 list-disc pl-5 text-muted-foreground">
        {reasons.map((r) => (
          <li key={r.code}>{r.message}</li>
        ))}
      </ul>
    </div>
  );
}

function FitMatrix({
  matrix,
  runMatrix,
}: {
  matrix: OpportunitySummary["role_fit_matrix"];
  runMatrix?: unknown[] | null;
}) {
  const rows = (runMatrix?.length ? runMatrix : matrix) as OpportunitySummary["role_fit_matrix"];
  if (!rows?.length) {
    return <EmptyState title="No fit matrix" description="Run agents or refresh ranking to populate role fit." />;
  }
  return (
    <table className="w-full text-left text-xs">
      <thead>
        <tr className="border-b border-border text-muted-foreground">
          <th className="py-2 pr-2">Requirement</th>
          <th className="py-2 pr-2">Status</th>
          <th className="py-2">Rationale</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((row, i) => (
          <tr key={`${row.requirement}-${i}`} className="border-b border-border/60">
            <td className="py-2 pr-2 font-medium">{row.requirement}</td>
            <td className="py-2 pr-2">{row.status}</td>
            <td className="py-2 text-muted-foreground">{row.rationale}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function CompanyBriefPanel({
  brief,
  runId,
}: {
  brief: SafeRunState["company_brief"];
  runId: string | null;
}) {
  if (!brief) {
    return (
      <EmptyState
        title="No company brief"
        description={runId ? "Research is still running or did not produce a brief yet." : "Run agents to fetch a sourced company brief."}
      />
    );
  }
  return (
    <div className="space-y-3 text-sm">
      <p className="font-semibold">{brief.company_name}</p>
      {brief.source_urls?.length ? (
        <ul className="list-disc pl-5">
          {brief.source_urls.map((url) => (
            <li key={url}>
              <ExternalLink href={url}>{url}</ExternalLink>
            </li>
          ))}
        </ul>
      ) : null}
      {brief.product && typeof brief.product === "object" && "text" in brief.product ? (
        <p>{String((brief.product as { text: string }).text)}</p>
      ) : null}
    </div>
  );
}

function OutreachPanel({ state }: { state: SafeRunState | null }) {
  if (!state?.outreach_summary && !state?.outreach_approval_artifact) {
    return <EmptyState title="No outreach draft" description="Outreach appears after the pipeline completes that stage." />;
  }
  return (
    <div className="space-y-2 text-sm">
      {state.outreach_summary ? (
        <p className="text-muted-foreground">{String(state.outreach_summary)}</p>
      ) : null}
      {state.outreach_approval_artifact ? (
        <p>
          Draft: {state.outreach_approval_artifact.channel} · subject preview{" "}
          {state.outreach_approval_artifact.subject_preview ?? "—"} · body length{" "}
          {state.outreach_approval_artifact.body_length ?? 0} chars
        </p>
      ) : null}
    </div>
  );
}

function NotesPanel({
  opp,
  noteText,
  setNoteText,
  onSave,
}: {
  opp: OpportunitySummary;
  noteText: string;
  setNoteText: (v: string) => void;
  onSave: () => void;
}) {
  return (
    <div className="space-y-3">
      <Textarea rows={3} value={noteText} onChange={(e) => setNoteText(e.target.value)} placeholder="Add a note…" />
      <Button type="button" size="sm" onClick={onSave}>
        Save note
      </Button>
      {!opp.application_id ? (
        <p className="text-xs text-muted-foreground">Saving creates a pipeline application for this job.</p>
      ) : null}
    </div>
  );
}

function TimelinePanel({
  entries,
  connected,
  paused,
  streamError,
  payloadLabel,
  runId,
  onAbort,
  runBusy,
}: {
  entries: ReturnType<typeof useAgentTimeline>["entries"];
  connected: boolean;
  paused: boolean;
  streamError: string | null;
  payloadLabel: (p: (typeof entries)[0]["payload"]) => string | null;
  runId: string | null;
  onAbort: () => void;
  runBusy: boolean;
}) {
  if (!runId) {
    return <EmptyState title="No active run" description='Use "Run agents" to start a live timeline.' />;
  }
  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between gap-2">
        <p className="text-xs text-muted-foreground">
          {paused ? "Paused for your approval" : connected ? "Live (SSE)" : "Disconnected"}
          {streamError ? ` — ${streamError}` : ""}
        </p>
        {paused ? null : (
          <Button type="button" size="sm" variant="destructive" disabled={runBusy} onClick={onAbort}>
            Abort run
          </Button>
        )}
      </div>
      <ol className="space-y-2 text-xs">
        {entries.map((e) => (
          <li key={e.seq} className="rounded-md border border-border p-2">
            <div className="flex justify-between gap-2 font-mono text-[10px] text-muted-foreground">
              <span>#{e.seq}</span>
              {e.duration_ms != null ? <span>{e.duration_ms} ms</span> : null}
            </div>
            <p className="font-medium">{e.event_type}</p>
            {e.node ? <p className="text-muted-foreground">Node: {e.node}</p> : null}
            {payloadLabel(e.payload) ? (
              <p className="text-muted-foreground">{payloadLabel(e.payload)}</p>
            ) : null}
          </li>
        ))}
      </ol>
    </div>
  );
}