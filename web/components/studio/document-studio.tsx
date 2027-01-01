"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

import { ApiErrorDisplay } from "@/components/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  approveCvVersion,
  downloadCvExport,
  editClaim,
  fetchCvDiff,
  fetchStudioForJob,
  fetchStudioForVersion,
} from "@/lib/studio/api";
import { useRunEvents } from "@/lib/studio/use-run-events";
import type { ClaimStudioView, CvDiffResponse, CvStudioPayload } from "@/lib/studio/types";

type Props = {
  opportunityId: string;
  initialVersionId?: string | null;
};

function claimStatusBadge(status: ClaimStudioView["status"]) {
  if (status === "pass") {
    return <Badge>Verified</Badge>;
  }
  if (status === "blocked") {
    return (
      <Badge className="border-transparent bg-[hsl(var(--destructive))] text-[hsl(var(--destructive-foreground))]">
        Blocked
      </Badge>
    );
  }
  return (
    <Badge variant="outline" className="font-normal">
      Unverified
    </Badge>
  );
}

function diffHighlight(
  claimId: string,
  diff: CvDiffResponse | null,
): "added" | "reworded" | null {
  if (!diff) {
    return null;
  }
  if (diff.added.some((row) => row.claim_id === claimId)) {
    return "added";
  }
  if (diff.reworded.some((row) => row.claim_id === claimId)) {
    return "reworded";
  }
  return null;
}

export function DocumentStudio({ opportunityId, initialVersionId }: Props) {
  const [studio, setStudio] = useState<CvStudioPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [editText, setEditText] = useState("");
  const [showDiff, setShowDiff] = useState(false);
  const [diff, setDiff] = useState<CvDiffResponse | null>(null);
  const [busy, setBusy] = useState(false);

  const runId = studio?.approval.run_id ?? null;
  const { lastEvent, connected, error: sseError } = useRunEvents(runId);

  const selected = useMemo(
    () => studio?.claims.find((c) => c.claim_id === selectedId) ?? null,
    [selectedId, studio?.claims],
  );

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const payload = initialVersionId
        ? await fetchStudioForVersion(initialVersionId)
        : await fetchStudioForJob(opportunityId);
      setStudio(payload);
      setSelectedId((prev) => prev ?? payload.claims[0]?.claim_id ?? null);
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
  }, [initialVersionId, opportunityId]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (!studio || !showDiff || !studio.diff_base_version_id) {
      setDiff(null);
      return;
    }
    let cancelled = false;
    void fetchCvDiff(studio.version_id, studio.diff_base_version_id).then(
      (row) => {
        if (!cancelled) {
          setDiff(row);
        }
      },
      () => {
        if (!cancelled) {
          setDiff(null);
        }
      },
    );
    return () => {
      cancelled = true;
    };
  }, [showDiff, studio]);

  useEffect(() => {
    if (selected) {
      setEditText(selected.text);
    }
  }, [selected]);

  const refreshAfterVersionChange = useCallback((next: CvStudioPayload) => {
    setStudio(next);
    setSelectedId(next.claims.find((c) => c.claim_id === selectedId)?.claim_id ?? next.claims[0]?.claim_id ?? null);
    if (typeof window !== "undefined") {
      const url = new URL(window.location.href);
      url.searchParams.set("version", next.version_id);
      window.history.replaceState(null, "", url.toString());
    }
  }, [selectedId]);

  const onSaveEdit = async () => {
    if (!studio || !selected) {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const next = await editClaim(studio.version_id, {
        claim_id: selected.claim_id,
        text: editText,
        change_reason: "document_studio_inline_edit",
      });
      refreshAfterVersionChange(next);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  const onApprove = async () => {
    if (!studio) {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const next = await approveCvVersion(studio.version_id, studio.approval.content_sha256);
      refreshAfterVersionChange(next);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  const progressLabel = useMemo(() => {
    if (!lastEvent) {
      return studio?.run_status ? `Run: ${studio.run_status}` : null;
    }
    const phase = (lastEvent.payload?.phase as string | undefined) ?? lastEvent.event_type;
    const status = (lastEvent.payload?.status as string | undefined) ?? "";
    return [phase, status].filter(Boolean).join(" · ");
  }, [lastEvent, studio?.run_status]);

  if (loading && !studio) {
    return <p className="text-sm text-[hsl(var(--muted-foreground))]">Loading Document Studio…</p>;
  }

  if (error && !studio) {
    return <ApiErrorDisplay error={error} />;
  }

  if (!studio) {
    return null;
  }

  const header = studio.document.header;
  const approveDisabled = studio.status === "approved" || busy;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold">Document Studio</h1>
          <p className="text-sm text-[hsl(var(--muted-foreground))]">
            Version {studio.version_id.slice(0, 8)}… · {studio.status}
            {studio.artifact_verified ? " · verifier passed" : ""}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            variant="outline"
            aria-pressed={showDiff}
            disabled={!studio.diff_base_version_id}
            onClick={() => setShowDiff((v) => !v)}
          >
            {showDiff ? "Hide diff" : "Show diff"}
          </Button>
          <Button
            type="button"
            disabled={!studio.export.pdf_allowed || busy}
            onClick={() => void downloadCvExport(studio.version_id, "pdf")}
          >
            Download PDF
          </Button>
          <Button
            type="button"
            variant="outline"
            disabled={!studio.export.tex_allowed || busy}
            onClick={() => void downloadCvExport(studio.version_id, "tex")}
          >
            Download .tex
          </Button>
          <Button type="button" disabled={approveDisabled} onClick={() => void onApprove()}>
            Approve
          </Button>
        </div>
      </div>

      {error ? <ApiErrorDisplay error={error} /> : null}
      {sseError && runId ? (
        <p className="text-xs text-[hsl(var(--muted-foreground))]" role="status">
          {sseError}
        </p>
      ) : null}
      {progressLabel ? (
        <p className="text-xs text-[hsl(var(--muted-foreground))]" role="status" aria-live="polite">
          {connected ? "Live · " : ""}
          {progressLabel}
        </p>
      ) : null}

      <div className="grid gap-4 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Tailored document</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4 text-sm">
            {header ? (
              <div className="border-b border-[hsl(var(--border))] pb-3">
                <p className="font-medium">{header.full_name}</p>
                <p className="text-[hsl(var(--muted-foreground))]">{header.email}</p>
                {header.location ? <p>{header.location}</p> : null}
              </div>
            ) : null}
            <ul className="space-y-2" role="list">
              {studio.claims.map((claim) => {
                const hi = diffHighlight(claim.claim_id, diff);
                const isSelected = claim.claim_id === selectedId;
                return (
                  <li key={claim.claim_id}>
                    <button
                      type="button"
                      className={`flex w-full items-start gap-2 rounded-md border px-3 py-2 text-left transition-colors ${
                        isSelected
                          ? "border-[hsl(var(--primary))] bg-[hsl(var(--muted))]"
                          : "border-[hsl(var(--border))] hover:bg-[hsl(var(--muted))]"
                      } ${hi === "added" ? "border-l-4 border-l-green-600" : ""} ${
                        hi === "reworded" ? "border-l-4 border-l-amber-500" : ""
                      }`}
                      onClick={() => setSelectedId(claim.claim_id)}
                      onMouseEnter={() => setSelectedId(claim.claim_id)}
                      onFocus={() => setSelectedId(claim.claim_id)}
                    >
                      <span className="flex-1 whitespace-pre-wrap">{claim.text}</span>
                      {claimStatusBadge(claim.status)}
                    </button>
                  </li>
                );
              })}
            </ul>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-base">Evidence & actions</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            {selected ? (
              <>
                <p className="text-xs text-[hsl(var(--muted-foreground))]">Claim path: {selected.path}</p>
                <form
                  className="space-y-2"
                  onSubmit={(e) => {
                    e.preventDefault();
                    void onSaveEdit();
                  }}
                >
                  <Label htmlFor="claim-edit">Inline edit (creates new version)</Label>
                  <Textarea
                    id="claim-edit"
                    value={editText}
                    rows={5}
                    onChange={(e) => setEditText(e.target.value)}
                  />
                  <Button type="submit" disabled={busy || editText.trim() === selected.text}>
                    Save & re-verify
                  </Button>
                </form>
                <div>
                  <h3 className="mb-2 text-sm font-medium">Supporting evidence</h3>
                  {selected.evidence_summaries.length === 0 ? (
                    <p className="text-sm text-[hsl(var(--muted-foreground))]">No summaries available.</p>
                  ) : (
                    <ul className="space-y-2 text-sm" role="list">
                      {selected.evidence_summaries.map((summary, idx) => (
                        <li
                          key={`${selected.evidence_ids[idx] ?? idx}`}
                          className="rounded-md border border-[hsl(var(--border))] bg-[hsl(var(--muted))]/40 px-3 py-2"
                        >
                          {summary}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </>
            ) : (
              <p className="text-sm text-[hsl(var(--muted-foreground))]">
                Select a claim to inspect evidence or edit.
              </p>
            )}
            <p className="text-xs text-[hsl(var(--muted-foreground))]">
              Approval binds to hash{" "}
              <code className="text-[11px]">{studio.approval.content_sha256.slice(0, 12)}…</code>
            </p>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}