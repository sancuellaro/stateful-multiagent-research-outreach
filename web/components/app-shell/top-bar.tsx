"use client";

import { CircleHelp, Menu, Monitor, Moon, Sun } from "lucide-react";
import Link from "next/link";

import { Button } from "@/components/ui/button";
import { useTheme } from "@/components/theme-provider";
import type { ThemeMode } from "@/lib/theme";
import { startProductTour } from "@/lib/tour";

export function TopBar({
  workspaceLabel,
  usageHint,
  userEmail,
  onOpenDrawer,
  sidebarCollapsed,
  onToggleSidebar,
}: {
  workspaceLabel: string;
  usageHint: string | null;
  userEmail: string | null;
  onOpenDrawer: () => void;
  sidebarCollapsed: boolean;
  onToggleSidebar: () => void;
}) {
  const { mode, setMode } = useTheme();

  const cycleTheme = () => {
    const order: ThemeMode[] = ["light", "dark", "system"];
    const next = order[(order.indexOf(mode) + 1) % order.length];
    setMode(next);
  };

  const ThemeIcon = mode === "dark" ? Moon : mode === "light" ? Sun : Monitor;

  return (
    <header className="flex h-14 shrink-0 items-center gap-3 border-b border-border bg-card px-4">
      <Button
        type="button"
        variant="ghost"
        size="sm"
        className="md:hidden"
        onClick={onOpenDrawer}
        aria-label="Open navigation"
      >
        <Menu className="h-5 w-5" />
      </Button>
      <Button
        type="button"
        variant="ghost"
        size="sm"
        className="hidden md:inline-flex"
        onClick={onToggleSidebar}
        aria-label={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
      >
        <Menu className="h-5 w-5" />
      </Button>
      <div className="min-w-0 flex-1">
        <p className="truncate text-sm font-medium">{workspaceLabel}</p>
        {usageHint ? (
          <p className="mt-0.5 inline-flex max-w-full truncate rounded-full border border-border bg-background px-2 py-0.5 text-[11px] font-medium text-muted-foreground">
            {usageHint}
          </p>
        ) : null}
      </div>
      <Button type="button" variant="outline" size="sm" onClick={() => startProductTour()}>
        <CircleHelp className="h-4 w-4" />
        <span className="hidden sm:inline">Tour</span>
      </Button>
      <Button type="button" variant="outline" size="sm" onClick={cycleTheme} aria-label="Toggle theme">
        <ThemeIcon className="h-4 w-4" />
        <span className="hidden sm:inline capitalize">{mode}</span>
      </Button>
      <div className="hidden text-right text-xs sm:block">
        {userEmail ? (
          <p className="max-w-[12rem] truncate text-muted-foreground">{userEmail}</p>
        ) : (
          <Link href="/login" className="text-accent hover:underline">
            Sign in
          </Link>
        )}
      </div>
    </header>
  );
}