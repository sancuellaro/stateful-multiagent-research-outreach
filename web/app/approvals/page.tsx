"use client";

import { useCallback, useEffect, useState } from "react";

import { ApprovalWorkbench } from "@/components/approvals/approval-workbench";
import { EmptyState } from "@/components/empty-state";
import { ErrorState } from "@/components/error-state";
import { PageHeader } from "@/components/page-header";
import { CardSkeleton } from "@/components/loading-skeleton";
import { fetchApprovalQueue, type QueueItemSummary } from "@/lib/api/approvals-queue";

export default function ApprovalsPage() {
  const [items, setItems] = useState<QueueItemSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const rows = await fetchApprovalQueue();
      setItems(rows);
      setSelectedId((prev) => prev ?? rows[0]?.queue_id ?? null);
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <div>
      <PageHeader
        tourId="page-approvals"
        title="Human Approval Queue"
        description="Step 5: review outreach drafts and tailored documents. Nothing is sent from this screen — copy and send manually."
      />
      {error ? <ErrorState error={error} title="Could not load queue" /> : null}
      {loading ? (
        <CardSkeleton />
      ) : items.length === 0 ? (
        <EmptyState
          title="Nothing pending"
          description="When a run pauses for your decision, it will appear here with bound content hashes."
        />
      ) : (
        <ApprovalWorkbench
          items={items}
          selectedId={selectedId}
          onSelect={setSelectedId}
          onRefreshList={() => void load()}
        />
      )}
    </div>
  );
}