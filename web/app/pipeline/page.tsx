"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { KanbanBoard } from "@/components/pipeline/kanban-board";
import { OpportunityDrawer } from "@/components/opportunities/opportunity-drawer";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { fetchKanbanBoard, type ApplicationCard } from "@/lib/api/applications";
import { useMediaQuery } from "@/lib/hooks/use-media-query";
import { KANBAN_COLUMN_ORDER } from "@/lib/pipeline/columns";

export default function PipelinePage() {
  const [columns, setColumns] = useState<Record<string, ApplicationCard[]>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [drawerJobId, setDrawerJobId] = useState<string | null>(null);
  const mobileList = useMediaQuery("(max-width: 767px)");

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const board = await fetchKanbanBoard();
      const next: Record<string, ApplicationCard[]> = {};
      for (const col of KANBAN_COLUMN_ORDER) {
        next[col] = board.columns[col] ?? [];
      }
      setColumns(next);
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
        tourId="page-pipeline"
        title="Outreach Pipeline"
        description="Step 4: track each application. Drag cards or use the keyboard move control when a card is focused."
        actions={
          <Button variant="outline" asChild>
            <Link href="/opportunities">Opportunities</Link>
          </Button>
        }
      />

      <KanbanBoard
        columns={columns}
        loading={loading}
        error={error}
        mobileList={mobileList}
        onBoardChange={setColumns}
        onOpenJob={setDrawerJobId}
      />

      {drawerJobId ? (
        <OpportunityDrawer jobId={drawerJobId} onClose={() => setDrawerJobId(null)} />
      ) : null}
    </div>
  );
}