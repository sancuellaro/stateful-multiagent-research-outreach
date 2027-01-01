import { apiFetch } from "@/lib/api/client";

export type RunSummary = {
  id: string;
  graph_name: string;
  status: string;
  created_at: string;
  updated_at: string;
  last_error?: string | null;
};

export type RunSseMessage = {
  seq: number;
  event_type: string;
  node: string | null;
  payload: Record<string, string | number | boolean | null> | null;
  created_at: string;
};

export type SafeRunState = {
  research_complete: boolean;
  fit_complete: boolean;
  outreach_complete: boolean;
  approval_complete: boolean;
  export_unlocked: boolean;
  research_summary?: unknown;
  fit_summary?: unknown;
  outreach_summary?: unknown;
  role_fit_score?: number | null;
  run_status?: string | null;
  company_brief?: {
    company_name: string;
    source_urls: string[];
    product?: { text: string; source_url?: string | null };
    customers?: { text: string; source_url?: string | null }[];
    talking_points?: { text: string; source_url?: string | null }[];
    [key: string]: unknown;
  } | null;
  role_fit_matrix?: unknown[] | null;
  outreach_approval_artifact?: {
    channel?: string;
    subject_preview?: string;
    body_length?: number;
  } | null;
};

const ORIGIN = typeof window !== "undefined" ? window.location.origin : "http://localhost:3000";

export function runEventsUrl(runId: string): string {
  return `${ORIGIN}/api/runs/${runId}/events`;
}

export async function createResearchRunForJob(
  jobId: string,
  jobDescription: string,
  companyName: string,
): Promise<RunSummary> {
  return apiFetch<RunSummary>("/runs", {
    method: "POST",
    json: {
      graph_name: "research_pipeline",
      input: {
        job_description_text: jobDescription,
        company_name: companyName,
        job_id: jobId,
      },
    },
  });
}

export async function abortRun(runId: string): Promise<RunSummary> {
  return apiFetch<RunSummary>(`/runs/${runId}/abort`, { method: "POST" });
}

export async function fetchRunState(runId: string): Promise<SafeRunState & { run_id: string }> {
  const payload = await apiFetch<{ run_id: string; state: SafeRunState }>(`/runs/${runId}/state`);
  return { ...payload.state, run_id: payload.run_id };
}