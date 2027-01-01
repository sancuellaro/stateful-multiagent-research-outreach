import { cn } from "@/lib/utils";

export function Alert({
  className,
  variant = "default",
  ...props
}: React.HTMLAttributes<HTMLDivElement> & { variant?: "default" | "destructive" }) {
  return (
    <div
      role="alert"
      className={cn(
        "rounded-md border px-4 py-3 text-sm",
        variant === "default" && "border-[hsl(var(--border))] bg-[hsl(var(--muted))]",
        variant === "destructive" &&
          "border-[hsl(var(--destructive))] bg-red-50 text-[hsl(var(--destructive))]",
        className,
      )}
      {...props}
    />
  );
}