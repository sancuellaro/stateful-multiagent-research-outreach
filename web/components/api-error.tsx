import { Alert } from "@/components/ui/alert";
import { ApiError } from "@/lib/api/errors";

export function ApiErrorDisplay({ error }: { error: unknown }) {
  if (!(error instanceof ApiError)) {
    return <Alert variant="destructive">Something went wrong.</Alert>;
  }
  return (
    <Alert variant="destructive">
      <p>{error.message}</p>
      {error.requestId ? (
        <p className="mt-1 text-xs opacity-80">Request ID: {error.requestId}</p>
      ) : null}
    </Alert>
  );
}