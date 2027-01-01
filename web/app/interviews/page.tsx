"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { EmptyState } from "@/components/empty-state";
import { ErrorState } from "@/components/error-state";
import { PageHeader } from "@/components/page-header";
import { CardSkeleton } from "@/components/loading-skeleton";
import { StatusBadge } from "@/components/ui/status-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { fetchPracticeOverview, type PracticeOverview } from "@/lib/api/insights";

export default function InterviewsPage() {
  const [data, setData] = useState<PracticeOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setData(await fetchPracticeOverview());
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const hasContent =
    data && (data.question_sets.length > 0 || data.mock_sessions.some((s) => s.weak_spots.length > 0 || s.run_status));

  return (
    <div className="space-y-6">
      <PageHeader
        tourId="page-practice"
        title="Practice"
        description="Question sets from study briefs and recorded mock interview sessions in your workspace."
      />
      {data ? <p className="text-sm text-muted-foreground">{data.scope_note}</p> : null}
      {error ? <ErrorState error={error} title="Could not load practice overview" /> : null}
      {loading ? (
        <CardSkeleton />
      ) : !hasContent ? (
        <EmptyState
          title="No practice sets yet"
          description="Generate a study brief from Opportunity Matching or Knowledge, then run a mock interview when connected to an agent run."
          action={
            <Button variant="outline" asChild>
              <Link href="/insights">View opportunity matching</Link>
            </Button>
          }
        />
      ) : (
        <>
          <Card>
            <CardHeader>
              <CardTitle>Question sets</CardTitle>
              <p className="text-sm text-muted-foreground">Interview questions attached to saved study briefs.</p>
            </CardHeader>
            <CardContent>
              {data!.question_sets.length === 0 ? (
                <p className="text-sm text-muted-foreground">No study briefs with interview questions yet.</p>
              ) : (
                <ul className="divide-y divide-border rounded-lg border border-border">
                  {data!.question_sets.map((set) => (
                    <li
                      key={set.id}
                      className="flex flex-col gap-2 px-3 py-3 sm:flex-row sm:items-center sm:justify-between"
                    >
                      <div className="min-w-0">
                        <p className="font-medium">{set.title}</p>
                        <p className="text-xs text-muted-foreground">
                          {set.question_count} question{set.question_count === 1 ? "" : "s"} · from {set.source.replaceAll("_", " ")}
                        </p>
                      </div>
                      <Button variant="outline" size="sm" asChild>
                        <Link href="/knowledge">Open in Knowledge</Link>
                      </Button>
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>Mock sessions</CardTitle>
              <p className="text-sm text-muted-foreground">
                Grouped weak spots and runs tagged as mock interview practice.
              </p>
            </CardHeader>
            <CardContent>
              {data!.mock_sessions.length === 0 ? (
                <p className="text-sm text-muted-foreground">No mock sessions recorded yet.</p>
              ) : (
                <ul className="space-y-3">
                  {data!.mock_sessions.map((session) => (
                    <li key={session.session_id} className="rounded-lg border border-border bg-card p-3">
                      <div className="flex flex-wrap items-center gap-2">
                        <p className="font-medium">{session.opportunity_title ?? "Practice session"}</p>
                        {session.run_status ? (
                          <StatusBadge
                            status={session.run_status === "success" ? "verified" : "running"}
                            label={session.run_status}
                          />
                        ) : null}
                      </div>
                      <p className="mt-1 font-mono text-xs text-muted-foreground">{session.session_id}</p>
                      {session.weak_spots.length > 0 ? (
                        <ul className="mt-2 list-inside list-disc text-sm text-muted-foreground">
                          {session.weak_spots.map((topic) => (
                            <li key={topic}>{topic}</li>
                          ))}
                        </ul>
                      ) : (
                        <p className="mt-2 text-sm text-muted-foreground">No weak spots logged for this session.</p>
                      )}
                      {session.last_recorded_at ? (
                        <p className="mt-2 text-xs text-muted-foreground">
                          Updated {new Date(session.last_recorded_at).toLocaleString()}
                        </p>
                      ) : null}
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>
        </>
      )}
    </div>
  );
}