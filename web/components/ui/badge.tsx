import * as React from "react";

import { cn } from "@/lib/utils";

export function Badge({
  className,
  variant = "default",
  ...props
}: React.HTMLAttributes<HTMLSpanElement> & { variant?: "default" | "secondary" | "outline" }) {
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold",
        variant === "default" && "border-transparent bg-[hsl(var(--primary))] text-white",
        variant === "secondary" && "border-transparent bg-[hsl(var(--muted))] text-foreground",
        variant === "outline" && "border-[hsl(var(--border))]",
        className,
      )}
      {...props}
    />
  );
}