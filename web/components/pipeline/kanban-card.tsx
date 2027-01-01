"use client";

import { useDraggable } from "@dnd-kit/core";
import { CSS } from "@dnd-kit/utilities";
import { useEffect, useRef, useState } from "react";

import { StatusBadge } from "@/components/ui/status-badge";
import type { ApplicationCard } from "@/lib/api/applications";
import { COLUMN_LABELS, KANBAN_COLUMN_ORDER, type KanbanColumnId } from "@/lib/pipeline/columns";
import { cn } from "@/lib/utils";

export function KanbanCard({
  card,
  columnId,
  onOpen,
  onMoveColumn,
}: {
  card: ApplicationCard;
  columnId: KanbanColumnId;
  onOpen: () => void;
  onMoveColumn: (toStatus: KanbanColumnId) => void;
}) {
  const { attributes, listeners, setNodeRef, transform, isDragging } = useDraggable({
    id: card.id,
    data: { columnId, card },
  });
  const [kbOpen, setKbOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const el = rootRef.current;
    if (!el) {
      return;
    }
    const onFocus = () => setKbOpen(true);
    const onBlur = (ev: FocusEvent) => {
      if (!el.contains(ev.relatedTarget as Node)) {
        setKbOpen(false);
      }
    };
    el.addEventListener("focusin", onFocus);
    el.addEventListener("focusout", onBlur);
    return () => {
      el.removeEventListener("focusin", onFocus);
      el.removeEventListener("focusout", onBlur);
    };
  }, []);

  const style = transform
    ? { transform: CSS.Translate.toString(transform), opacity: isDragging ? 0.6 : 1 }
    : undefined;

  return (
    <div
      ref={(node) => {
        setNodeRef(node);
        rootRef.current = node;
      }}
      style={style}
      className={cn(
        "rounded-md border border-border bg-card p-3 shadow-sm outline-none focus-visible:ring-2 focus-visible:ring-ring",
        isDragging && "z-10",
      )}
      {...listeners}
      {...attributes}
    >
      <button type="button" className="w-full text-left" onClick={onOpen}>
        <p className="text-sm font-medium leading-snug">{card.job_title}</p>
        <p className="text-xs text-muted-foreground">{card.company_name}</p>
        {card.next_action ? (
          <p className="mt-2 text-xs text-muted-foreground">Next: {card.next_action}</p>
        ) : null}
      </button>

      {kbOpen ? (
        <div className="mt-3 space-y-1 border-t border-border pt-2">
          <p className="text-xs font-medium text-foreground">Keyboard move</p>
          <p className="text-xs text-muted-foreground">
            Pick a column — same as drag and drop. Focus another card to close.
          </p>
          <label className="block text-xs">
            <span className="sr-only">Move card to column</span>
            <select
              className="mt-1 w-full rounded-md border border-border bg-background px-2 py-1.5 text-xs"
              value={columnId}
              onChange={(e) => onMoveColumn(e.target.value as KanbanColumnId)}
            >
              {KANBAN_COLUMN_ORDER.map((col) => (
                <option key={col} value={col}>
                  {COLUMN_LABELS[col]}
                </option>
              ))}
            </select>
          </label>
        </div>
      ) : null}

      <div className="mt-2">
        <StatusBadge status="draft" label={COLUMN_LABELS[columnId]} />
      </div>
    </div>
  );
}