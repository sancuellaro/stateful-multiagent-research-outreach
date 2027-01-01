export const KANBAN_COLUMN_ORDER = [
  "saved",
  "preparing",
  "ready",
  "applied",
  "screening",
  "interview",
  "offer",
] as const;

export type KanbanColumnId = (typeof KANBAN_COLUMN_ORDER)[number];

export const COLUMN_LABELS: Record<KanbanColumnId, string> = {
  saved: "Saved",
  preparing: "Preparing",
  ready: "Ready to apply",
  applied: "Applied",
  screening: "Screening",
  interview: "Interview",
  offer: "Offer",
};

export function formatStatusLabel(status: string): string {
  const key = status as KanbanColumnId;
  return COLUMN_LABELS[key] ?? status.replace(/_/g, " ");
}