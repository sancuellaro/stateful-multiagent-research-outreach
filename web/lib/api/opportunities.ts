import { apiFetch } from "@/lib/api/client";

export type OpportunitySummary = {
  job_id: string;
  company_id: string | null;
  company_name: string;
  title: string;
  location: string | null;
  apply_url: string | null;
  is_remote: boolean | null;
  description_preview: string | null;
  has_description: boolean;
  prefilter_score: number | null;
  role_fit_score: number | null;
  effective_score: number | null;
  attention_rank: number | null;
  stale: boolean;
  prefilter_reasons: { code: string; message: string; passed: boolean }[];
  filtered_out_reasons: { code: string; message: string; passed: boolean }[];
  role_fit_matrix: {
    requirement: string;
    category: string;
    status: string;
    evidence_ids: string[];
    rationale: string;
  }[];
  scored_at: string | null;
  application_id: string | null;
  application_status: string | null;
};

export type OpportunityListParams = {
  min_score?: number;
  include_filtered_out?: boolean;
  q?: string;
};

export async function fetchOpportunities(
  params: OpportunityListParams = {},
): Promise<OpportunitySummary[]> {
  const query = new URLSearchParams();
  if (params.min_score != null) {
    query.set("min_score", String(params.min_score));
  }
  if (params.include_filtered_out === false) {
    query.set("include_filtered_out", "false");
  }
  if (params.q) {
    query.set("q", params.q);
  }
  const suffix = query.size ? `?${query.toString()}` : "";
  return apiFetch<OpportunitySummary[]>(`/opportunities${suffix}`);
}

export async function fetchOpportunity(jobId: string): Promise<OpportunitySummary> {
  return apiFetch<OpportunitySummary>(`/opportunities/${jobId}`);
}

export async function pasteOpportunity(body: {
  title: string;
  description_text?: string;
  apply_url?: string;
  company_name?: string;
  page_url?: string;
}): Promise<{ job_id: string; title: string; company_name: string }> {
  return apiFetch("/opportunities/paste", { method: "POST", json: body });
}