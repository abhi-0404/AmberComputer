import {
  Activity, Bot, BriefcaseBusiness, FolderKanban, LayoutDashboard, PlusCircle, Route, Settings, ShieldCheck,
  type LucideIcon,
} from "lucide-react";

export interface NavItem {
  to: string;
  label: string;
  icon: LucideIcon;
  description: string;
  phase: number; // which build phase delivers this screen
}

export const NAV_ITEMS: NavItem[] = [
  { to: "/dashboard", label: "Overview", icon: LayoutDashboard, phase: 1,
    description: "Your project at a glance." },
  { to: "/new-job", label: "New Job", icon: PlusCircle, phase: 2,
    description: "Describe work in plain English and Amber plans it." },
  { to: "/jobs", label: "My Jobs", icon: BriefcaseBusiness, phase: 2,
    description: "Every job Amber is handling, with live progress." },
  { to: "/job-journey", label: "Job Journey", icon: Route, phase: 3,
    description: "Follow how Amber works, what has happened and what comes next." },
  { to: "/approvals", label: "Approvals", icon: ShieldCheck, phase: 3,
    description: "Review and approve actions before Amber performs them." },
  { to: "/specialists", label: "AI Specialists", icon: Bot, phase: 2,
    description: "The specialist agents Amber coordinates." },
  { to: "/activity", label: "Activity Log", icon: Activity, phase: 3,
    description: "A transparent record of everything Amber did." },
  { to: "/projects", label: "Projects & Docs", icon: FolderKanban, phase: 4,
    description: "Projects, documents, vendors and records." },
  { to: "/settings", label: "Settings", icon: Settings, phase: 4,
    description: "Profile, AI model, integrations and preferences." },
];
