"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { EmptyState } from "@/components/empty-state";
import { ErrorState } from "@/components/error-state";
import { CardSkeleton } from "@/components/loading-skeleton";
import { PageHeader } from "@/components/page-header";
import { WorkflowSteps } from "@/components/workflow-steps";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { StatusBadge } from "@/components/ui/status-badge";
import { fetchApprovalQueue, type QueueItemSummary } from "@/lib/api/approvals-queue";
import { fetchApplicationStats, fetchMe, type ApplicationStats } from "@/lib/api/dashboard";
import { loadOnboarding } from "@/lib/onboarding";

export default function DashboardPage() {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [stats, setStats] = useState<ApplicationStats | null>(null);
  const [approvals, setApprovals] = useState<QueueItemSummary[]>([]);
  const [onboardingDone, setOnboardingDone] = useState(true);

  useEffect(() => {
    setOnboardingDone(loadOnboarding().completed);
  }, []);

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      setLoading(true);
      setError(null);
      try {
        await fetchMe();
        const s = await fetchApplicationStats();
        const queue = await fetchApprovalQueue();
        if (!cancelled) {
          setStats(s);
          setApprovals(queue);
        }
      } catch (err) {
        if (!cancelled) {
          setError(err);
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  const due = stats?.follow_ups_due ?? [];
  const overdue = stats?.follow_ups_overdue ?? [];

  return (
    <div>
      <PageHeader
        tourId="page-dashboard"
        title="Dashboard"
        description="Start here: verify evidence, discover opportunities, then review drafts before you send anything."
        actions={
          !onboardingDone ? (
            <Button asChild>
              <Link href="/onboarding">Continue onboarding</Link>
            </Button>
          ) : null
        }
      />

      <WorkflowSteps />

      {error ? <ErrorState error={error} title="Could not load dashboard" /> : null}

      {loading ? (
        <div className="grid gap-4 md:grid-cols-2">
          <CardSkeleton />
          <CardSkeleton />
        </div>
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Next actions</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3 text-sm">
              {due.length === 0 && overdue.length === 0 ? (
                <EmptyState
                  title="No follow-ups due"
                  description="Add follow-ups on an application to see them here."
                  action={
                    <Button variant="outline" size="sm" asChild>
                      <Link href="/opportunities">View opportunities</Link>
                    </Button>
                  }
                />
              ) : (
                <ul className="space-y-2">
                  {[...overdue, ...due].slice(0, 5).map((row, index) => (
                    <li
                      key={`${row.application_id}-${row.follow_up_id ?? "next"}-${row.due_at ?? index}`}
                      className="flex items-start justify-between gap-2 rounded-md border border-border px-3 py-2"
                    >
                      <span>{row.label ?? row.action ?? "Follow up"}</span>
                      <StatusBadge
                        status={overdue.includes(row) ? "failed" : "pending"}
                        label={overdue.includes(row) ? "Overdue" : "Due"}
                      />
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-base">Pending approvals</CardTitle>
            </CardHeader>
            <CardContent>
              {approvals.length === 0 ? (
                <EmptyState
                  title="No pending approvals"
                  description="When a run pauses for your decision, it appears here and in the approval queue."
                  action={
                    <Button variant="outline" size="sm" asChild>
                      <Link href="/approvals">Open approvals</Link>
                    </Button>
                  }
                />
              ) : (
                <ul className="space-y-2 text-sm">
                  {approvals.slice(0, 5).map((item) => (
                    <li key={item.queue_id} className="rounded-md border border-border px-3 py-2">
                      <p className="font-medium">{item.preview || item.title}</p>
                    </li>
                  ))}
                  <li key="review-all-approvals">
                    <Link href="/approvals" className="text-sm text-[hsl(var(--primary))] hover:underline">
                      Review all {approvals.length} pending
                    </Link>
                  </li>
                </ul>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-base">Pipeline snapshot</CardTitle>
            </CardHeader>
            <CardContent>
              {stats && Object.keys(stats.by_column).length > 0 ? (
                <dl className="grid grid-cols-2 gap-3 text-sm">
                  {Object.entries(stats.by_column).map(([col, count]) => (
                    <div key={col} className="rounded-md border border-border px-3 py-2">
                      <dt className="text-muted-foreground">{col.replaceAll("_", " ")}</dt>
                      <dd className="text-lg font-semibold">{count}</dd>
                    </div>
                  ))}
                </dl>
              ) : (
                <EmptyState
                  title="No applications yet"
                  description="Create an application from an opportunity to populate the pipeline."
                  action={
                    <Button variant="outline" size="sm" asChild>
                      <Link href="/onboarding">Launch first run</Link>
                    </Button>
                  }
                />
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-base">Review gate</CardTitle>
            </CardHeader>
            <CardContent className="space-y-2 text-sm">
              <p>Outreach stays in this workspace until you approve a draft.</p>
              <p className="text-muted-foreground">
                Nothing is emailed or messaged automatically. Local runs use the mock model unless you configure a provider key.
              </p>
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}