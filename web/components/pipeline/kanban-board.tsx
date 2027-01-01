"use client";

import {
  DndContext,
  DragOverlay,
  PointerSensor,
  useSensor,
  useSensors,
  type DragEndEvent,
  type DragStartEvent,
} from "@dnd-kit/core";
import { useDroppable } from "@dnd-kit/core";
import { useCallback, useState } from "react";

import { KanbanCard } from "@/components/pipeline/kanban-card";
import { ErrorState } from "@/components/error-state";
import { CardSkeleton } from "@/components/loading-skeleton";
import type { ApplicationCard } from "@/lib/api/applications";
import { moveApplication } from "@/lib/api/applications";
import { ApiError } from "@/lib/api/errors";
import {
  COLUMN_LABELS,
  KANBAN_COLUMN_ORDER,
  type KanbanColumnId,
} from "@/lib/pipeline/columns";

function KanbanColumn({
  columnId,
  cards,
  onOpenCard,
  onMoveCard,
}: {
  columnId: KanbanColumnId;
  cards: ApplicationCard[];
  onOpenCard: (card: ApplicationCard) => void;
  onMoveCard: (card: ApplicationCard, to: KanbanColumnId) => void;
}) {
  const { setNodeRef, isOver } = useDroppable({ id: columnId });
  return (
    <div
      ref={setNodeRef}
      className={`flex w-72 shrink-0 flex-col rounded-lg border border-border bg-muted/30 p-2 md:w-64 ${
        isOver ? "ring-2 ring-accent" : ""
      }`}
    >
      <header className="mb-2 flex items-center justify-between px-1">
        <h2 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
          {COLUMN_LABELS[columnId]}
        </h2>
        <span className="font-mono text-xs text-muted-foreground">{cards.length}</span>
      </header>
      <ul className="flex min-h-[4rem] flex-col gap-2">
        {cards.map((card) => (
          <li key={card.id}>
            <KanbanCard
              card={card}
              columnId={columnId}
              onOpen={() => onOpenCard(card)}
              onMoveColumn={(to) => {
                if (to !== columnId) {
                  onMoveCard(card, to);
                }
              }}
            />
          </li>
        ))}
      </ul>
    </div>
  );
}

function ListColumnView({
  columnId,
  cards,
  onOpenCard,
  onMoveCard,
}: {
  columnId: KanbanColumnId;
  cards: ApplicationCard[];
  onOpenCard: (card: ApplicationCard) => void;
  onMoveCard: (card: ApplicationCard, to: KanbanColumnId) => void;
}) {
  if (!cards.length) {
    return null;
  }
  return (
    <section className="mb-6">
      <h2 className="mb-2 text-sm font-semibold">{COLUMN_LABELS[columnId]}</h2>
      <ul className="space-y-2">
        {cards.map((card) => (
          <li key={card.id}>
            <KanbanCard
              card={card}
              columnId={columnId}
              onOpen={() => onOpenCard(card)}
              onMoveColumn={(to) => onMoveCard(card, to)}
            />
          </li>
        ))}
      </ul>
    </section>
  );
}

export function KanbanBoard({
  columns,
  loading,
  error,
  mobileList,
  onBoardChange,
  onOpenJob,
}: {
  columns: Record<string, ApplicationCard[]>;
  loading: boolean;
  error: unknown;
  mobileList: boolean;
  onBoardChange: (next: Record<string, ApplicationCard[]>) => void;
  onOpenJob: (jobId: string) => void;
}) {
  const [active, setActive] = useState<ApplicationCard | null>(null);
  const sensors = useSensors(useSensor(PointerSensor, { activationConstraint: { distance: 6 } }));

  const applyMove = useCallback(
    async (card: ApplicationCard, from: KanbanColumnId, to: KanbanColumnId) => {
      if (from === to) {
        return;
      }
      const snapshot = structuredClone(columns);
      const next: Record<string, ApplicationCard[]> = {};
      for (const col of KANBAN_COLUMN_ORDER) {
        next[col] = [...(columns[col] ?? [])];
      }
      next[from] = next[from].filter((c) => c.id !== card.id);
      const optimistic = { ...card, status: to, version: card.version + 1 };
      next[to] = [optimistic, ...next[to]];
      onBoardChange(next);
      try {
        const updated = await moveApplication(card.id, {
          to_status: to,
          expected_version: card.version,
        });
        onBoardChange({
          ...next,
          [to]: next[to].map((c) =>
            c.id === card.id
              ? {
                  ...c,
                  ...updated,
                  job_title: updated.job_title ?? card.job_title,
                  company_name: updated.company_name ?? card.company_name,
                }
              : c,
          ),
        });
      } catch (err) {
        onBoardChange(snapshot);
        if (err instanceof ApiError && err.status === 409) {
          throw new Error("Someone else moved this card. Board refreshed — try again.");
        }
        throw err;
      }
    },
    [columns, onBoardChange],
  );

  const onDragStart = (event: DragStartEvent) => {
    const data = event.active.data.current;
    if (data?.card) {
      setActive(data.card as ApplicationCard);
    }
  };

  const onDragEnd = async (event: DragEndEvent) => {
    setActive(null);
    const card = event.active.data.current?.card as ApplicationCard | undefined;
    const from = event.active.data.current?.columnId as KanbanColumnId | undefined;
    const to = event.over?.id as KanbanColumnId | undefined;
    if (!card || !from || !to || from === to) {
      return;
    }
    try {
      await applyMove(card, from, to);
    } catch (e) {
      console.error(e);
    }
  };

  if (loading) {
    return (
      <div className="grid gap-4 md:grid-cols-2">
        <CardSkeleton />
        <CardSkeleton />
      </div>
    );
  }
  if (error) {
    return <ErrorState error={error} title="Could not load pipeline" />;
  }

  const handleOpen = (card: ApplicationCard) => onOpenJob(card.job_id);

  if (mobileList) {
    return (
      <div>
        {KANBAN_COLUMN_ORDER.map((col) => (
          <ListColumnView
            key={col}
            columnId={col}
            cards={columns[col] ?? []}
            onOpenCard={handleOpen}
            onMoveCard={(card, to) => void applyMove(card, col, to)}
          />
        ))}
      </div>
    );
  }

  return (
    <DndContext sensors={sensors} onDragStart={onDragStart} onDragEnd={(e) => void onDragEnd(e)}>
      <div className="-mx-4 flex gap-3 overflow-x-auto px-4 pb-4 md:mx-0 md:px-0">
        {KANBAN_COLUMN_ORDER.map((col) => (
          <KanbanColumn
            key={col}
            columnId={col}
            cards={columns[col] ?? []}
            onOpenCard={handleOpen}
            onMoveCard={(card, to) => void applyMove(card, col, to)}
          />
        ))}
      </div>
      <DragOverlay>
        {active ? (
          <div className="w-64 rounded-md border border-border bg-card p-3 shadow-md">
            <p className="text-sm font-medium">{active.job_title}</p>
            <p className="text-xs text-muted-foreground">{active.company_name}</p>
          </div>
        ) : null}
      </DragOverlay>
    </DndContext>
  );
}