import Link from "next/link";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { startProductTour } from "@/lib/tour";

const STEPS = [
  {
    n: "1",
    title: "Verify evidence",
    body: "Upload a CV and mark true claims as verified.",
    href: "/evidence",
    cta: "Open Evidence Vault",
  },
  {
    n: "2",
    title: "Add knowledge",
    body: "Store notes and sources the research run can cite.",
    href: "/knowledge",
    cta: "Open Knowledge",
  },
  {
    n: "3",
    title: "Discover opportunities",
    body: "Sync public boards or paste a role so fit can be scored against evidence.",
    href: "/opportunities",
    cta: "Open Opportunities",
  },
  {
    n: "4",
    title: "Track the pipeline",
    body: "Move the application as research and drafting progress.",
    href: "/pipeline",
    cta: "Open Pipeline",
  },
  {
    n: "5",
    title: "Approve drafts",
    body: "Review outreach and CV text. Copy and send it yourself.",
    href: "/approvals",
    cta: "Open Approvals",
  },
] as const;

export function WorkflowSteps() {
  return (
    <Card data-tour="workflow" className="page-enter mb-6">
      <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <CardTitle className="text-base">How to use this workspace</CardTitle>
          <p className="mt-1 max-w-2xl text-sm text-muted-foreground">
            Five steps from verified evidence to a draft you send yourself. Nothing leaves the
            platform automatically.
          </p>
        </div>
        <Button type="button" variant="outline" size="sm" onClick={() => startProductTour()}>
          Start guided tour
        </Button>
      </CardHeader>
      <CardContent>
        <ol className="grid gap-3 md:grid-cols-2 xl:grid-cols-5">
          {STEPS.map((step, index) => (
            <li
              key={step.n}
              className="stagger-item rounded-lg border border-border bg-background p-3"
              style={{ animationDelay: `${index * 60}ms` }}
            >
              <p className="text-xs font-medium text-muted-foreground">Step {step.n}</p>
              <p className="mt-1 text-sm font-semibold">{step.title}</p>
              <p className="mt-1 text-xs leading-5 text-muted-foreground">{step.body}</p>
              <Link
                href={step.href}
                className="mt-3 inline-flex text-xs font-medium text-[hsl(var(--primary))] hover:underline"
              >
                {step.cta}
              </Link>
            </li>
          ))}
        </ol>
      </CardContent>
    </Card>
  );
}
