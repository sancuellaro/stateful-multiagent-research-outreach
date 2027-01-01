import type { LucideIcon } from "lucide-react";
import {
  BarChart3,
  BookOpen,
  Briefcase,
  FileCheck,
  FolderKanban,
  LayoutDashboard,
  MessageSquare,
  Mic,
  Settings,
  Shield,
  Sparkles,
} from "lucide-react";

export type NavItem = {
  href: string;
  label: string;
  hint: string;
  tourId: string;
  icon: LucideIcon;
  adminOnly?: boolean;
};

export const MAIN_NAV: NavItem[] = [
  {
    href: "/dashboard",
    label: "Dashboard",
    hint: "Next actions and the 7-step path",
    tourId: "nav-dashboard",
    icon: LayoutDashboard,
  },
  {
    href: "/opportunities",
    label: "Opportunities",
    hint: "Discover boards and score fit",
    tourId: "nav-opportunities",
    icon: Briefcase,
  },
  {
    href: "/pipeline",
    label: "Outreach Pipeline",
    hint: "Track applications on a board",
    tourId: "nav-pipeline",
    icon: MessageSquare,
  },
  {
    href: "/approvals",
    label: "Approvals",
    hint: "Review drafts before you send",
    tourId: "nav-approvals",
    icon: FileCheck,
  },
  {
    href: "/evidence",
    label: "Evidence Vault",
    hint: "Verify claims from your CV",
    tourId: "nav-evidence",
    icon: Shield,
  },
  {
    href: "/knowledge",
    label: "Knowledge",
    hint: "Store and search source notes",
    tourId: "nav-knowledge",
    icon: BookOpen,
  },
  {
    href: "/studio",
    label: "Document Studio",
    hint: "Tailor a CV per opportunity",
    tourId: "nav-studio",
    icon: FolderKanban,
  },
  {
    href: "/insights",
    label: "Opportunity Matching",
    hint: "See skill coverage and gaps",
    tourId: "nav-insights",
    icon: BarChart3,
  },
  {
    href: "/interviews",
    label: "Practice",
    hint: "Interview questions and mocks",
    tourId: "nav-practice",
    icon: Mic,
  },
  {
    href: "/settings/keys",
    label: "Settings",
    hint: "Provider keys for this workspace",
    tourId: "nav-settings",
    icon: Settings,
  },
];

export const ADMIN_NAV: NavItem = {
  href: "/admin",
  label: "Admin Console",
  hint: "Workspace administration",
  tourId: "nav-admin",
  icon: Sparkles,
  adminOnly: true,
};

export const AUTH_PATHS = new Set(["/login", "/register"]);
