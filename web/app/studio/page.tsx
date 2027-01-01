import Link from "next/link";

import { EmptyState } from "@/components/empty-state";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";

export default function DocumentStudioIndexPage() {
  return (
    <div>
      <PageHeader
        tourId="page-studio"
        title="Document Studio"
        description="Step 6: review a tailored CV for one opportunity. Open it from an opportunity after you have a job id."
      />
      <EmptyState
        title="Choose an opportunity"
        description="Open Document Studio from an opportunity row once you have a job id, e.g. /studio/{job_id}. Browse opportunities to copy an id."
        action={
          <Button asChild>
            <Link href="/opportunities">Opportunities</Link>
          </Button>
        }
      />
    </div>
  );
}