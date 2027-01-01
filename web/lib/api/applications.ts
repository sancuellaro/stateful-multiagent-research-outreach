import { apiFetch } from "@/lib/api/client";

export type ApplicationCard = {
  id: string;
  job_id: string;
  company_id: string;
  status: string;
  version: number;
  user_notes: { id?: string; text: string; created_at?: string }[];
  contacts: Record<string, unknown>[];
  next_action: string | null;
  due_at: string | null;
  follow_ups: Record<string, unknown>[];
  approved_cv_version_id: string | null;
  created_at: string;
  updated_at: string;
  job_title: string;
  company_name: string;
};

export type KanbanBoard = {
  columns: Record<string, ApplicationCard[]>;
};

export async function fetchKanbanBoard(): Promise<KanbanBoard> {
  return apiFetch<KanbanBoard>("/applications/kanban");
}

export async function moveApplication(
  applicationId: string,
  body: { to_status: string; expected_version: number; note?: string },
): Promise<ApplicationCard> {
  return apiFetch<ApplicationCard>(`/applications/${applicationId}/move`, {
    method: "POST",
    json: body,
  });
}

export async function createApplication(jobId: string): Promise<ApplicationCard> {
  return apiFetch<ApplicationCard>("/applications", {
    method: "POST",
    json: { job_id: jobId },
  });
}

export type ApplicationDetail = Omit<ApplicationCard, "job_title" | "company_name"> &
  Partial<Pick<ApplicationCard, "job_title" | "company_name">>;

export async function fetchApplication(applicationId: string): Promise<ApplicationDetail> {
  return apiFetch<ApplicationDetail>(`/applications/${applicationId}`);
}

export async function addApplicationNote(
  applicationId: string,
  text: string,
  expectedVersion: number,
): Promise<ApplicationCard> {
  return apiFetch<ApplicationCard>(`/applications/${applicationId}/notes`, {
    method: "POST",
    json: { text, expected_version: expectedVersion },
  });
}