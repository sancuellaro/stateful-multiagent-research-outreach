import { apiFetch } from "@/lib/api/client";
import type { CvDiffResponse, CvStudioPayload } from "@/lib/studio/types";

const ORIGIN = typeof window !== "undefined" ? window.location.origin : "http://localhost:3000";

export async function fetchStudioForJob(jobId: string): Promise<CvStudioPayload> {
  return apiFetch<CvStudioPayload>(`/cv/jobs/${jobId}/studio`);
}

export async function fetchStudioForVersion(versionId: string): Promise<CvStudioPayload> {
  return apiFetch<CvStudioPayload>(`/cv/${versionId}/studio`);
}

export async function editClaim(
  versionId: string,
  body: { claim_id: string; text: string; change_reason?: string },
): Promise<CvStudioPayload> {
  return apiFetch<CvStudioPayload>(`/cv/${versionId}/edit`, {
    method: "POST",
    json: body,
  });
}

export async function approveCvVersion(
  versionId: string,
  contentSha256: string,
): Promise<CvStudioPayload> {
  return apiFetch<CvStudioPayload>(`/cv/${versionId}/approve`, {
    method: "POST",
    json: { content_sha256: contentSha256 },
  });
}

export async function fetchCvDiff(headId: string, baseId: string): Promise<CvDiffResponse> {
  return apiFetch<CvDiffResponse>(`/cv/${headId}/diff?base=${encodeURIComponent(baseId)}`);
}

export async function downloadCvExport(versionId: string, fmt: "pdf" | "tex"): Promise<void> {
  const path = fmt === "pdf" ? `/cv/${versionId}/export.pdf` : `/cv/${versionId}/export.tex`;
  const res = await fetch(`/api${path}`, { credentials: "include" });
  if (!res.ok) {
    throw new Error(`Download failed (${res.status})`);
  }
  const blob = await res.blob();
  const dispo = res.headers.get("Content-Disposition") ?? "";
  const match = /filename="([^"]+)"/.exec(dispo);
  const filename = match?.[1] ?? `cv-${versionId}.${fmt === "pdf" ? "pdf" : "tex"}`;
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export function runEventsUrl(runId: string): string {
  return `${ORIGIN}/api/runs/${runId}/events`;
}