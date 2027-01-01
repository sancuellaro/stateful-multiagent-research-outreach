export type ClaimStudioStatus = "pass" | "blocked" | "unverified";

export type ClaimStudioView = {
  claim_id: string;
  path: string;
  text: string;
  evidence_ids: string[];
  evidence_summaries: string[];
  status: ClaimStudioStatus;
};

export type StudioExportFlags = {
  pdf_allowed: boolean;
  tex_allowed: boolean;
  is_final: boolean;
};

export type StudioApprovalBinding = {
  content_sha256: string;
  artifact_version: number;
  approval_id: string | null;
  run_id: string | null;
};

export type CvStudioPayload = {
  version_id: string;
  parent_version_id: string | null;
  job_id: string;
  application_id: string | null;
  status: string;
  change_reason: string | null;
  document: {
    header?: {
      full_name?: string;
      email?: string;
      phone?: string | null;
      location?: string | null;
    };
  };
  claims: ClaimStudioView[];
  diff_base_version_id: string | null;
  export: StudioExportFlags;
  approval: StudioApprovalBinding;
  verifier_report: Record<string, unknown> | null;
  run_status: string | null;
  artifact_verified: boolean;
};

export type CvDiffResponse = {
  base_version_id: string;
  head_version_id: string;
  added: { claim_id: string; path: string }[];
  removed: { claim_id: string; path: string }[];
  reworded: { claim_id: string; path: string; head_text: string; base_text: string }[];
  moved: { claim_id: string; from_path: string; to_path: string }[];
};

export type RunSseMessage = {
  seq: number;
  event_type: string;
  node: string | null;
  payload: Record<string, unknown> | null;
  created_at: string;
};