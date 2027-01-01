import { Alert } from "@/components/ui/alert";
import { ApiError } from "@/lib/api/errors";

export function ErrorState({ error, title = "Something went wrong" }: { error: unknown; title?: string }) {
  const requestId = error instanceof ApiError ? error.requestId : null;
  const message = error instanceof ApiError ? error.message : "Try again or contact support.";
  return (
    <Alert variant="destructive">
      <p className="font-medium">{title}</p>
      <p className="mt-1 text-sm">{message}</p>
      {requestId ? (
        <p className="mt-2 font-mono text-xs opacity-90">request_id: {requestId}</p>
      ) : null}
    </Alert>
  );
}