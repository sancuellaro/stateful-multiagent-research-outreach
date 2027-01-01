import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

export type AppStatus =
  | "verified"
  | "draft"
  | "blocked"
  | "pending"
  | "running"
  | "failed";

const styles: Record<AppStatus, string> = {
  verified: "border-transparent bg-[hsl(var(--success))] text-[hsl(var(--success-foreground))]",
  draft: "border-transparent bg-[hsl(var(--warning))] text-[hsl(var(--warning-foreground))]",
  blocked: "border-transparent bg-[hsl(var(--danger))] text-[hsl(var(--danger-foreground))]",
  pending: "border-transparent bg-[hsl(var(--warning))] text-[hsl(var(--warning-foreground))]",
  running: "border-transparent bg-[hsl(var(--accent))] text-[hsl(var(--accent-foreground))]",
  failed: "border-transparent bg-[hsl(var(--danger))] text-[hsl(var(--danger-foreground))]",
};

const labels: Record<AppStatus, string> = {
  verified: "Verified",
  draft: "Draft",
  blocked: "Blocked",
  pending: "Pending approval",
  running: "Running",
  failed: "Failed",
};

export function StatusBadge({
  status,
  className,
  label,
}: {
  status: AppStatus;
  className?: string;
  label?: string;
}) {
  return (
    <Badge className={cn("font-medium", styles[status], className)}>{label ?? labels[status]}</Badge>
  );
}