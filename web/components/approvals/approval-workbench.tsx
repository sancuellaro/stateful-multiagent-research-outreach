"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { ClaimHighlightedText } from "@/components/approvals/claim-highlighted-text";
import { EmptyState } from "@/components/empty-state";
import { ErrorState } from "@/components/error-state";
import { CardSkeleton } from "@/components/loading-skeleton";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import { StatusBadge } from "@/components/ui/status-badge";
import { ApiError } from "@/lib/api/errors";
import {
  fetchQueueDetail,
  markManualSent,
  newDecisionKey,
  submitApprovalDecision,
  type QueueItemDetail,
  type QueueItemSummary,
} from "@/lib/api/approvals-queue";
import { useMediaQuery } from "@/lib/hooks/use-media-query";
import { cn } from "@/lib/utils";

export function ApprovalWorkbench({
  items,
  selectedId,
  onSelect,
  onRefreshList,
}: {
  items: QueueItemSummary[];
  selectedId: string | null;
  onSelect: (id: string) => void;
  onRefreshList: () => void;
}) {
  const [detail, setDetail] = useState<QueueItemDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [draftBody, setDraftBody] = useState("");
  const [rejectOpen, setRejectOpen] = useState(false);
  const [rejectReason, setRejectReason] = useState("");
  const [staleNotice, setStaleNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [copyMsg, setCopyMsg] = useState<string | null>(null);
  const [mobilePane, setMobilePane] = useState<"original" | "draft">("draft");
  const narrow = useMediaQuery("(max-width: 767px)");

  const loadDetail = useCallback(async (queueId: string) => {
    setLoading(true);
    setError(null);
    setStaleNotice(null);
    try {
      const row = await fetchQueueDetail(queueId);
      setDetail(row);
      setDraftBody(row.draft_body);
    } catch (err) {
      setError(err);
      setDetail(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (selectedId) {
      void loadDetail(selectedId);
    } else {
      setDetail(null);
    }
  }, [selectedId, loadDetail]);

  const submit = async (action: "approve" | "edit" | "reject", extra?: Partial<{ new_content: string; reject_reason: string }>) => {
    if (!detail?.approval_id || !detail.run_id || !detail.content_sha256) {
      return;
    }
    setBusy(true);
    setStaleNotice(null);
    try {
      await submitApprovalDecision(detail.run_id, detail.approval_id, {
        action,
        content_sha256: detail.content_sha256,
        artifact_version: detail.artifact_version,
        decision_idempotency_key: newDecisionKey(),
        ...extra,
      });
      await loadDetail(detail.queue_id);
      onRefreshList();
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setStaleNotice("Content changed on the server. Reloaded the latest version — review and try again.");
        if (selectedId) {
          await loadDetail(selectedId);
        }
      } else {
        setError(err);
      }
    } finally {
      setBusy(false);
      setRejectOpen(false);
    }
  };

  const copyDraft = async () => {
    const text = detail?.draft_body ?? draftBody;
    try {
      await navigator.clipboard.writeText(text);
      setCopyMsg("Copied to clipboard");
    } catch {
      setCopyMsg("Copy failed — select text manually");
    }
  };

  const onMarkSent = async () => {
    if (!detail?.approval_id) {
      return;
    }
    setBusy(true);
    try {
      await markManualSent(detail.approval_id);
      await loadDetail(detail.queue_id);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  const charCount = draftBody.length;
  const overLimit = detail?.character_limit != null && charCount > detail.character_limit;

  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(220px,280px)_1fr]">
      <aside>
        <h2 className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
          Pending
        </h2>
        <ul className="space-y-1">
          {items.map((item) => (
            <li key={item.queue_id}>
              <button
                type="button"
                className={cn(
                  "w-full rounded-md border px-3 py-2 text-left text-sm",
                  selectedId === item.queue_id ? "border-accent bg-muted" : "border-border",
                )}
                onClick={() => onSelect(item.queue_id)}
              >
                <p className="font-medium leading-snug">{item.title}</p>
                <p className="text-xs text-muted-foreground">
                  {item.kind === "tailored_cv" ? "Document" : item.channel}
                </p>
              </button>
            </li>
          ))}
        </ul>
      </aside>

      <section>
        {!selectedId ? (
          <EmptyState title="Select an item" description="Choose a pending draft from the queue." />
        ) : null}
        {loading ? <CardSkeleton /> : null}
        {error ? <ErrorState error={error} title="Could not load item" /> : null}
        {staleNotice ? (
          <p className="mb-3 rounded-md border border-warning bg-muted px-3 py-2 text-sm" role="status">
            {staleNotice}
          </p>
        ) : null}

        {detail && !loading ? (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-lg font-semibold">
                  {detail.subject || detail.original_body.slice(0, 72) || "Outreach draft"}
                </h2>
                <p className="text-sm text-muted-foreground">
                  {detail.channel} · v{detail.artifact_version}
                </p>
              </div>
              {detail.kind === "tailored_cv" && detail.job_id ? (
                <Button asChild size="sm" variant="outline">
                  <Link href={`/studio/${detail.job_id}`}>Open in Document Studio</Link>
                </Button>
              ) : null}
            </div>

            {(detail.lint_warnings.length > 0 || detail.verifier_warnings.length > 0) && (
              <div className="rounded-md border border-border bg-muted/40 p-3 text-xs">
                <p className="font-semibold">Warnings</p>
                <ul className="mt-1 list-disc pl-4">
                  {[...detail.lint_warnings, ...detail.verifier_warnings].map((w) => (
                    <li key={w}>{w}</li>
                  ))}
                </ul>
              </div>
            )}

            {detail.character_limit != null ? (
              <p className={cn("text-xs font-mono", overLimit && "text-destructive")}>
                Characters: {charCount} / {detail.character_limit}
                {overLimit ? " (over limit)" : ""}
              </p>
            ) : null}

            {narrow ? (
              <div className="flex gap-1 border-b border-border">
                {(["original", "draft"] as const).map((pane) => (
                  <button
                    key={pane}
                    type="button"
                    className={cn(
                      "flex-1 py-2 text-xs font-medium capitalize",
                      mobilePane === pane ? "border-b-2 border-accent" : "text-muted-foreground",
                    )}
                    onClick={() => setMobilePane(pane)}
                  >
                    {pane}
                  </button>
                ))}
              </div>
            ) : null}

            <div className={cn("grid gap-4", !narrow && "md:grid-cols-2")}>
              {(!narrow || mobilePane === "original") && (
                <div className="rounded-lg border border-border p-3">
                  <h3 className="mb-2 text-xs font-semibold uppercase text-muted-foreground">Original</h3>
                  <ClaimHighlightedText body={detail.original_body} claims={detail.claims} />
                </div>
              )}
              {(!narrow || mobilePane === "draft") && (
                <div className="rounded-lg border border-border p-3">
                  <h3 className="mb-2 text-xs font-semibold uppercase text-muted-foreground">Draft</h3>
                  {detail.kind === "outreach_draft" && detail.status === "pending" ? (
                    <Textarea
                      rows={12}
                      value={draftBody}
                      onChange={(e) => setDraftBody(e.target.value)}
                      aria-label="Editable outreach draft"
                    />
                  ) : (
                    <ClaimHighlightedText body={draftBody} claims={detail.claims} />
                  )}
                </div>
              )}
            </div>

            {detail.status === "pending" && detail.kind === "outreach_draft" ? (
              <div className="flex flex-wrap gap-2">
                <Button type="button" disabled={busy} onClick={() => void submit("approve")}>
                  Approve
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  disabled={busy}
                  onClick={() => void submit("edit", { new_content: draftBody })}
                >
                  Save edit
                </Button>
                <Button type="button" variant="destructive" disabled={busy} onClick={() => setRejectOpen(true)}>
                  Reject
                </Button>
              </div>
            ) : (
              <div className="space-y-2 rounded-md border border-border p-3">
                <StatusBadge status="verified" label={`Status: ${detail.status}`} />
                {detail.manual_sent_at ? (
                  <p className="text-xs text-muted-foreground">Marked sent {detail.manual_sent_at}</p>
                ) : (
                  <div className="flex flex-wrap gap-2">
                    <Button type="button" variant="outline" onClick={() => void copyDraft()}>
                      Copy to clipboard
                    </Button>
                    <Button type="button" disabled={busy} onClick={() => void onMarkSent()}>
                      Mark as sent
                    </Button>
                  </div>
                )}
                {copyMsg ? <p className="text-xs text-muted-foreground">{copyMsg}</p> : null}
              </div>
            )}

            {rejectOpen ? (
              <div className="rounded-lg border border-border p-4">
                <Label htmlFor="reject-reason">Reject reason</Label>
                <Textarea
                  id="reject-reason"
                  rows={3}
                  className="mt-1"
                  value={rejectReason}
                  onChange={(e) => setRejectReason(e.target.value)}
                />
                <div className="mt-2 flex gap-2">
                  <Button
                    type="button"
                    variant="destructive"
                    disabled={busy || !rejectReason.trim()}
                    onClick={() => void submit("reject", { reject_reason: rejectReason.trim() })}
                  >
                    Confirm reject
                  </Button>
                  <Button type="button" variant="ghost" onClick={() => setRejectOpen(false)}>
                    Cancel
                  </Button>
                </div>
              </div>
            ) : null}
          </div>
        ) : null}
      </section>
    </div>
  );
}