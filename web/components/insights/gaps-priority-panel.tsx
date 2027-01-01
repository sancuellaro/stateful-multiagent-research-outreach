"use client";

import Link from "next/link";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { createStudyBrief, type GapPriorityRow } from "@/lib/api/insights";

type Props = {
  gaps: GapPriorityRow[];
  onBriefCreated?: () => void;
};

export function GapsPriorityPanel({ gaps, onBriefCreated }: Props) {
  const [busyReq, setBusyReq] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function generateBrief(gap: GapPriorityRow) {
    setBusyReq(gap.requirement);
    setError(null);
    try {
      await createStudyBrief({
        opportunity_title: `Study plan: ${gap.requirement}`,
        topics: gap.study_topics.length ? gap.study_topics : [gap.requirement],
      });
      onBriefCreated?.();
    } catch {
      setError("Could not generate study brief. Check Knowledge sources and try again.");
    } finally {
      setBusyReq(null);
    }
  }

  if (gaps.length === 0) {
    return (
      <p className="text-sm text-muted-foreground">
        No gaps ranked yet — role-fit analysis will populate this list from your opportunities.
      </p>
    );
  }

  return (
    <div className="space-y-3">
      {error ? <p className="text-sm text-danger">{error}</p> : null}
      <ol className="space-y-2">
        {gaps.map((gap, index) => (
          <li
            key={gap.requirement}
            className="flex flex-col gap-2 rounded-lg border border-border bg-card p-3 sm:flex-row sm:items-center sm:justify-between"
          >
            <div className="min-w-0">
              <p className="font-medium">
                <span className="text-muted-foreground">{index + 1}. </span>
                {gap.requirement}
              </p>
              <p className="text-xs text-muted-foreground">
                {gap.gap_count} gap{gap.gap_count === 1 ? "" : "s"}
                {gap.partial_count > 0 ? ` · ${gap.partial_count} partial` : ""} · priority{" "}
                {gap.priority_score.toFixed(2)}
              </p>
            </div>
            <div className="flex shrink-0 flex-wrap gap-2">
              {gap.existing_study_brief_doc_id ? (
                <Button variant="outline" size="sm" asChild>
                  <Link href="/knowledge">Open study brief</Link>
                </Button>
              ) : (
                <Button
                  variant="default"
                  size="sm"
                  disabled={busyReq === gap.requirement}
                  onClick={() => void generateBrief(gap)}
                >
                  {busyReq === gap.requirement ? "Generating…" : "Generate study brief"}
                </Button>
              )}
            </div>
          </li>
        ))}
      </ol>
    </div>
  );
}