import { apiFetch } from "@/lib/api/client";

export type QueueItemSummary = {
  queue_id: string;
  kind: "outreach_draft" | "tailored_cv";
  title: string;
  preview: string;
  channel: string | null;
  status: string;
  run_status: string | null;
  approval_id: string | null;
  cv_version_id: string | null;
  run_id: string | null;
  job_id: string | null;
  updated_at: string;
};

export type QueueItemDetail = {
  queue_id: string;
  kind: "outreach_draft" | "tailored_cv";
  approval_id: string | null;
  cv_version_id: string | null;
  run_id: string | null;
  job_id: string | null;
  artifact_type: string | null;
  status: string;
  run_status: string | null;
  artifact_version: number;
  content_sha256: string | null;
  channel: string | null;
  language: string | null;
  subject: string | null;
  original_body: string;
  draft_body: string;
  claims: { text: string; evidence_id?: string; company_source_url?: string }[];
  lint_warnings: string[];
  verifier_warnings: string[];
  character_limit: number | null;
  character_count: number;
  manual_sent_at: string | null;
  follow_up_due_at: string | null;
};

export type SubmitDecisionBody = {
  action: "approve" | "edit" | "reject";
  content_sha256: string;
  artifact_version: number;
  comment?: string;
  new_content?: string;
  reject_reason?: string;
  decision_idempotency_key: string;
};

export async function fetchApprovalQueue(): Promise<QueueItemSummary[]> {
  return apiFetch<QueueItemSummary[]>("/approvals/queue");
}

export async function fetchQueueDetail(queueId: string): Promise<QueueItemDetail> {
  return apiFetch<QueueItemDetail>(`/approvals/queue/${encodeURIComponent(queueId)}`);
}

export async function submitApprovalDecision(
  runId: string,
  approvalId: string,
  body: SubmitDecisionBody,
) {
  return apiFetch(`/runs/${runId}/approvals/${approvalId}/decision`, {
    method: "POST",
    json: body,
  });
}

export async function markManualSent(approvalId: string, followUpDays = 7) {
  return apiFetch<{ sent_at: string; follow_up_due_at: string }>(
    `/approvals/${approvalId}/mark-sent`,
    { method: "POST", json: { follow_up_days: followUpDays } },
  );
}

export function newDecisionKey(): string {
  if (typeof crypto !== "undefined" && crypto.randomUUID) {
    return crypto.randomUUID();
  }
  return `dec-${Date.now()}`;
}