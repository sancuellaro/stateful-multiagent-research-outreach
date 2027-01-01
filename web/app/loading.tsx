import { CardSkeleton, LoadingSkeleton } from "@/components/loading-skeleton";

export default function Loading() {
  return (
    <div className="page-enter space-y-4" aria-busy="true" aria-live="polite">
      <LoadingSkeleton className="h-8 w-48" />
      <LoadingSkeleton className="h-4 w-full max-w-xl" />
      <div className="grid gap-4 md:grid-cols-2">
        <CardSkeleton />
        <CardSkeleton />
        <CardSkeleton />
        <CardSkeleton />
      </div>
    </div>
  );
}
