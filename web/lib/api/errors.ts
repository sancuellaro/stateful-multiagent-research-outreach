export class ApiError extends Error {
  readonly status: number;
  readonly requestId: string | null;

  constructor(message: string, status: number, requestId: string | null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.requestId = requestId;
  }
}

export function detailMessage(body: unknown): string {
  if (!body || typeof body !== "object") {
    return "Request failed";
  }
  const record = body as Record<string, unknown>;
  if (typeof record.detail === "string") {
    return record.detail;
  }
  if (Array.isArray(record.detail)) {
    return record.detail.map((item) => JSON.stringify(item)).join("; ");
  }
  const envelope = record.error;
  if (envelope && typeof envelope === "object") {
    const message = (envelope as Record<string, unknown>).message;
    if (typeof message === "string" && message.trim()) {
      return message;
    }
  }
  return "Request failed";
}

export function runStartErrorMessage(error: unknown): string {
  if (error instanceof ApiError && error.status === 429) {
    if (error.message && error.message !== "Request failed") {
      return error.message;
    }
    return "This workspace started too many research runs. Wait a moment and try again.";
  }
  if (error instanceof Error && error.message) {
    return error.message;
  }
  return "Run failed to start";
}
