import { apiFetch } from "@/lib/api/client";

export type SkillCoverageRow = {
  requirement: string;
  category: string;
  opportunity_count: number;
  coverage_ratio: number;
  coverage_percent: number;
};

export type GapPriorityRow = {
  requirement: string;
  category: string;
  gap_count: number;
  partial_count: number;
  priority_score: number;
  study_topics: string[];
  existing_study_brief_doc_id: string | null;
};

export type WeakSpotRow = {
  doc_id: string;
  topic: string;
  opportunity_title: string | null;
  session_id: string | null;
  recorded_at: string | null;
};

export type OpportunityMatchingInsights = {
  sample_size: number;
  scope_note: string;
  skills: SkillCoverageRow[];
  gaps: GapPriorityRow[];
  study_briefs: { doc_id: string; title: string }[];
  weak_spots: WeakSpotRow[];
};

export type QuestionSetRow = {
  id: string;
  title: string;
  source: string;
  question_count: number;
  doc_id: string;
};

export type MockSessionRow = {
  session_id: string;
  opportunity_title: string | null;
  weak_spots: string[];
  run_status: string | null;
  last_recorded_at: string | null;
};

export type PracticeOverview = {
  question_sets: QuestionSetRow[];
  mock_sessions: MockSessionRow[];
  scope_note: string;
};

export async function fetchOpportunityMatchingInsights(): Promise<OpportunityMatchingInsights> {
  return apiFetch<OpportunityMatchingInsights>("/insights/opportunity-matching");
}

export async function fetchPracticeOverview(): Promise<PracticeOverview> {
  return apiFetch<PracticeOverview>("/practice/overview");
}

export type StudyBriefResponse = {
  doc_id: string;
  opportunity_title: string;
  gaps: unknown[];
  content: Record<string, unknown>;
};

export async function createStudyBrief(payload: {
  opportunity_title: string;
  topics: string[];
}): Promise<StudyBriefResponse> {
  return apiFetch<StudyBriefResponse>("/knowledge/study-briefs", {
    method: "POST",
    json: payload,
  });
}