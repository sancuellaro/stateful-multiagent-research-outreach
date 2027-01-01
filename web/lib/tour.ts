const KEY = "rop-tour-v1";

export const TOUR_START_EVENT = "rop-start-tour";

export type TourStep = {
  id: string;
  title: string;
  body: string;
  href?: string;
  target?: string;
};

export const TOUR_STEPS: TourStep[] = [
  {
    id: "welcome",
    title: "What this platform does",
    body: "Research & Outreach Platform helps you research an opportunity, match it to verified evidence, and prepare outreach drafts. Nothing is sent automatically — you review and send yourself.",
    href: "/dashboard",
    target: "workflow",
  },
  {
    id: "evidence",
    title: "1. Evidence Vault",
    body: "Upload a CV or portfolio PDF. Review extracted claims and verify the ones that are true. Later drafts can only use verified evidence.",
    href: "/evidence",
    target: "page-evidence",
  },
  {
    id: "knowledge",
    title: "2. Knowledge",
    body: "Add notes, company research, or source documents. Search them later so opportunity research stays grounded in your workspace.",
    href: "/knowledge",
    target: "page-knowledge",
  },
  {
    id: "opportunities",
    title: "3. Opportunities",
    body: "Add public Greenhouse, Lever, or Ashby boards and run the discovery agent. It syncs listings, follows public board links, and ranks roles against your verified evidence. You can still paste a listing by hand.",
    href: "/opportunities",
    target: "page-opportunities",
  },
  {
    id: "pipeline",
    title: "4. Outreach Pipeline",
    body: "Track each application on a Kanban board: researching, drafting, waiting for you, and follow-up. Move cards as the work progresses.",
    href: "/pipeline",
    target: "page-pipeline",
  },
  {
    id: "approvals",
    title: "5. Approvals",
    body: "When a run pauses, review the draft here. Approve, edit, or reject. Copy the text and send it yourself — the platform never auto-sends.",
    href: "/approvals",
    target: "page-approvals",
  },
  {
    id: "studio",
    title: "6. Document Studio",
    body: "Open a tailored CV for a specific opportunity. Claims stay tied to verified evidence so you can check every line before export.",
    href: "/studio",
    target: "page-studio",
  },
  {
    id: "practice",
    title: "7. Practice and matching",
    body: "Practice holds interview question sets and mock sessions. Opportunity Matching, next to it in the sidebar, shows skill coverage across your saved roles.",
    href: "/interviews",
    target: "page-practice",
  },
  {
    id: "done",
    title: "Start with evidence",
    body: "A practical first path: verify evidence, discover or paste an opportunity, launch a research run, then review the draft in Approvals. Replay this tour anytime from the top bar.",
    href: "/dashboard",
    target: "workflow",
  },
];

export function loadTourCompleted(): boolean {
  if (typeof window === "undefined") {
    return true;
  }
  return localStorage.getItem(KEY) === "done";
}

export function saveTourCompleted(): void {
  localStorage.setItem(KEY, "done");
}

export function startProductTour(): void {
  window.dispatchEvent(new Event(TOUR_START_EVENT));
}
