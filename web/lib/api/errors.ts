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
  return "Request failed";
}