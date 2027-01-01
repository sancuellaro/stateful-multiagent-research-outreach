"use client";

import Link, { useLinkStatus } from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useMemo } from "react";

import { ADMIN_NAV, MAIN_NAV, type NavItem } from "@/lib/navigation";
import { cn } from "@/lib/utils";

function LinkPendingDot() {
  const { pending } = useLinkStatus();
  return (
    <span
      className={cn(
        "ml-auto h-1.5 w-1.5 shrink-0 rounded-full bg-[hsl(var(--primary))] transition-opacity",
        pending ? "animate-pulse opacity-100" : "opacity-0",
      )}
      aria-hidden
    />
  );
}

export function SidebarNav({
  collapsed,
  isAdmin,
  onNavigate,
}: {
  collapsed: boolean;
  isAdmin: boolean;
  onNavigate?: () => void;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const items: NavItem[] = useMemo(
    () => (isAdmin ? [...MAIN_NAV, ADMIN_NAV] : MAIN_NAV),
    [isAdmin],
  );

  useEffect(() => {
    for (const item of items) {
      router.prefetch(item.href);
    }
  }, [items, router]);

  return (
    <nav className="flex flex-1 flex-col gap-1 overflow-y-auto p-2" aria-label="Main">
      {items.map((item) => {
        const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
        const Icon = item.icon;
        return (
          <Link
            key={`${item.href}-${item.label}`}
            href={item.href}
            prefetch
            data-tour={item.tourId}
            onClick={onNavigate}
            onMouseEnter={() => router.prefetch(item.href)}
            className={cn(
              "group flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-all duration-200",
              active
                ? "bg-muted text-foreground shadow-sm"
                : "text-muted-foreground hover:translate-x-0.5 hover:bg-muted/60 hover:text-foreground",
            )}
            title={collapsed ? `${item.label} — ${item.hint}` : undefined}
          >
            <Icon className="h-4 w-4 shrink-0 transition-transform duration-200 group-hover:scale-110" aria-hidden />
            {!collapsed ? (
              <span className="min-w-0 flex-1">
                <span className="block truncate">{item.label}</span>
                <span className="block truncate text-[11px] font-normal text-muted-foreground">
                  {item.hint}
                </span>
              </span>
            ) : null}
            {!collapsed ? <LinkPendingDot /> : null}
          </Link>
        );
      })}
    </nav>
  );
}
