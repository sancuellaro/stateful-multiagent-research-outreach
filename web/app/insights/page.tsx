"use client";

import { useCallback, useEffect, useState } from "react";

import { GapsPriorityPanel } from "@/components/insights/gaps-priority-panel";
import { SkillCoverageChart, SkillCoverageTable } from "@/components/insights/skill-coverage-chart";
import { WeakSpotsPanel } from "@/components/insights/weak-spots-panel";
import { EmptyState } from "@/components/empty-state";
import { ErrorState } from "@/components/error-state";
import { PageHeader } from "@/components/page-header";
import { CardSkeleton } from "@/components/loading-skeleton";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  fetchOpportunityMatchingInsights,
  type OpportunityMatchingInsights,
} from "@/lib/api/insights";

export default function InsightsPage() {
  const [data, setData] = useState<OpportunityMatchingInsights | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setData(await fetchOpportunityMatchingInsights());
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const sampleLabel =
    data && data.sample_size > 0
      ? `Based on ${data.sample_size} opportunit${data.sample_size === 1 ? "y" : "ies"} in your workspace.`
      : "No scored opportunities yet in your workspace.";

  return (
    <div className="space-y-6">
      <PageHeader
        title="Opportunity Matching"
        description="Aggregated skill coverage and study priorities from your active opportunities — not market-wide benchmarks."
      />
      {data ? (
        <p className="text-sm text-muted-foreground">{data.scope_note}</p>
      ) : null}
      {error ? <ErrorState error={error} title="Could not load insights" /> : null}
      {loading ? (
        <CardSkeleton />
      ) : !data ? null : data.sample_size === 0 ? (
        <EmptyState
          title="No matching data yet"
          description="Add opportunities and run role-fit scoring to see skill coverage and gap rankings."
        />
      ) : (
        <>
          <p className="text-sm font-medium text-foreground">{sampleLabel}</p>
          <Card>
            <CardHeader>
              <CardTitle>Most requested skills</CardTitle>
              <p className="text-sm text-muted-foreground">
                Average coverage across opportunities where each requirement appears. Chart shows top items; table lists
                all tracked requirements.
              </p>
            </CardHeader>
            <CardContent className="space-y-6">
              <SkillCoverageChart
                rows={data.skills}
                caption={`Bar chart of coverage percent for the top ${Math.min(12, data.skills.length)} skills`}
              />
              <SkillCoverageTable rows={data.skills} />
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>What to study first</CardTitle>
              <p className="text-sm text-muted-foreground">
                Gaps ranked by frequency and requirement weight in your opportunity set.
              </p>
            </CardHeader>
            <CardContent>
              <GapsPriorityPanel gaps={data.gaps} onBriefCreated={() => void load()} />
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>Practice weak spots</CardTitle>
              <p className="text-sm text-muted-foreground">Topics flagged during mock interviews in this workspace.</p>
            </CardHeader>
            <CardContent>
              <WeakSpotsPanel spots={data.weak_spots} />
            </CardContent>
          </Card>
        </>
      )}
    </div>
  );
}