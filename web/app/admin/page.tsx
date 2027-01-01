import { EmptyState } from "@/components/empty-state";
import { PageHeader } from "@/components/page-header";

export default function AdminPage() {
  return (
    <div>
      <PageHeader title="Admin Console" description="Workspace administration (admin role only)." />
      <EmptyState
        title="Admin tools"
        description="Invite codes and platform ping use /admin/* API routes. Connect controls here as admin endpoints grow."
      />
    </div>
  );
}