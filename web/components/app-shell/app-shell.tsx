"use client";

import { useEffect, useState, type ReactNode } from "react";
import { usePathname } from "next/navigation";

import { SidebarNav } from "@/components/app-shell/sidebar";
import { TopBar } from "@/components/app-shell/top-bar";
import { NavProgress } from "@/components/nav-progress";
import { ProductTour } from "@/components/product-tour";
import { fetchMe } from "@/lib/api/dashboard";
import { AUTH_PATHS } from "@/lib/navigation";
import { cn } from "@/lib/utils";

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const bare = AUTH_PATHS.has(pathname);
  const [collapsed, setCollapsed] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [workspaceLabel, setWorkspaceLabel] = useState("Research & Outreach Platform");
  const [userEmail, setUserEmail] = useState<string | null>(null);
  const [isAdmin, setIsAdmin] = useState(false);

  useEffect(() => {
    if (bare) {
      return;
    }
    void fetchMe()
      .then((me) => {
        setWorkspaceLabel(`Workspace ${me.workspace_id.slice(0, 8)}…`);
        setUserEmail(me.user.email);
        setIsAdmin(me.user.role === "admin");
      })
      .catch(() => {
        setUserEmail(null);
      });
  }, [bare]);

  if (bare) {
    return <>{children}</>;
  }

  return (
    <div className="flex min-h-screen bg-background">
      <NavProgress />
      <ProductTour />
      <aside
        className={cn(
          "hidden shrink-0 flex-col border-r border-border bg-card transition-[width] duration-200 md:flex",
          collapsed ? "w-16" : "w-72",
        )}
      >
        <div className={cn("border-b border-border px-4 py-4", collapsed && "px-2")}>
          {!collapsed ? (
            <p className="text-sm font-semibold leading-tight">Research &amp; Outreach Platform</p>
          ) : (
            <p className="text-center text-xs font-bold">ROP</p>
          )}
        </div>
        <SidebarNav collapsed={collapsed} isAdmin={isAdmin} />
      </aside>

      {drawerOpen ? (
        <div className="fixed inset-0 z-40 md:hidden">
          <button
            type="button"
            className="absolute inset-0 bg-black/50"
            aria-label="Close navigation"
            onClick={() => setDrawerOpen(false)}
          />
          <aside className="relative z-10 flex h-full w-64 flex-col border-r border-border bg-card shadow-sm">
            <div className="border-b border-border px-4 py-4">
              <p className="text-sm font-semibold">Research &amp; Outreach Platform</p>
            </div>
            <SidebarNav
              collapsed={false}
              isAdmin={isAdmin}
              onNavigate={() => setDrawerOpen(false)}
            />
          </aside>
        </div>
      ) : null}

      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar
          workspaceLabel={workspaceLabel}
          usageHint={userEmail ? "Mock LLM · drafts wait for your approval" : null}
          userEmail={userEmail}
          onOpenDrawer={() => setDrawerOpen(true)}
          sidebarCollapsed={collapsed}
          onToggleSidebar={() => setCollapsed((v) => !v)}
        />
        <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6">{children}</main>
      </div>
    </div>
  );
}