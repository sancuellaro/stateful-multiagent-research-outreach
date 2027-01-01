import type { WeakSpotRow } from "@/lib/api/insights";

type Props = {
  spots: WeakSpotRow[];
};

export function WeakSpotsPanel({ spots }: Props) {
  if (spots.length === 0) {
    return (
      <p className="text-sm text-muted-foreground">
        Mock interview weak spots will appear here after practice sessions are scored.
      </p>
    );
  }

  return (
    <ul className="space-y-2">
      {spots.slice(0, 15).map((spot) => (
        <li key={spot.doc_id} className="rounded-lg border border-border bg-card px-3 py-2 text-sm">
          <p className="font-medium">{spot.topic}</p>
          <p className="text-xs text-muted-foreground">
            {spot.opportunity_title ? `${spot.opportunity_title} · ` : ""}
            {spot.recorded_at ? new Date(spot.recorded_at).toLocaleDateString() : "Recorded"}
          </p>
        </li>
      ))}
    </ul>
  );
}