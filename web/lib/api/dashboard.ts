import { apiFetch, type MeResponse } from "@/lib/api/client";

export type ApplicationStats = {
  by_column: Record<string, number>;
  follow_ups_due: { application_id: string; follow_up_id?: string; label?: string; action?: string; due_at?: string }[];
  follow_ups_overdue: { application_id: string; follow_up_id?: string; label?: string; action?: string; due_at?: string }[];
};

export type RunSummary = {
  id: string;
  graph_name: string;
  status: string;
  created_at: string;
  updated_at: string;
};

export async function fetchMe(): Promise<MeResponse> {
  return apiFetch<MeResponse>("/auth/me");
}

export async function fetchApplicationStats(): Promise<ApplicationStats> {
  return apiFetch<ApplicationStats>("/applications/stats");
}

export async function fetchVaultSecretCount(): Promise<number> {
  const rows = await apiFetch<{ provider: string; label: string }[]>("/vault/secrets");
  return rows.length;
}

export async function createResearchRun(
  jobDescription: string,
  companyName: string,
): Promise<RunSummary> {
  return apiFetch<RunSummary>("/runs", {
    method: "POST",
    json: {
      graph_name: "research_pipeline",
      input: { job_description_text: jobDescription, company_name: companyName },
    },
  });
}