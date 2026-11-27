import { X } from "lucide-react";
import { NavLink } from "react-router-dom";
import { useAttention } from "../../context/AttentionContext";
import { Logo } from "../brand/Logo";
import { NAV_ITEMS } from "./navItems";

interface Props {
  mobileOpen: boolean;
  onClose: () => void;
}

/** Desktop: fixed sidebar. Mobile: slide-in drawer with a dark backdrop. */
export default function Sidebar({ mobileOpen, onClose }: Props) {
  const { pendingApprovals } = useAttention();
  return (
    <>
      {/* backdrop (mobile only) */}
      <div
        onClick={onClose}
        className={`fixed inset-0 z-30 bg-black/60 transition-opacity lg:hidden ${
          mobileOpen ? "opacity-100" : "pointer-events-none opacity-0"
        }`}
      />
      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-64 flex-col border-r border-line bg-surface transition-transform lg:static lg:translate-x-0 ${
          mobileOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex h-16 items-center justify-between px-5">
          <Logo />
          <button onClick={onClose} className="rounded-md p-1.5 text-muted hover:bg-card lg:hidden" aria-label="Close menu">
            <X size={18} />
          </button>
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              onClick={onClose}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors ${
                  isActive ? "bg-accent/10 text-accent" : "text-muted hover:bg-card hover:text-ink"
                }`
              }
            >
              <Icon size={18} strokeWidth={1.8} />
              {label}
              {to === "/approvals" && pendingApprovals > 0 && (
                <span className="ml-auto rounded-full bg-wait px-1.5 text-[11px] font-bold text-bg" aria-label={`${pendingApprovals} pending`}>
                  {pendingApprovals}
                </span>
              )}
            </NavLink>
          ))}
        </nav>

        <div className="m-3 rounded-lg border border-line bg-card p-3 text-xs text-muted">
          <p className="font-medium text-ink">Your AI Construction Project Engineer</p>
          <p className="mt-1">Give Amber a job in plain English. It plans, works and asks before acting.</p>
        </div>
      </aside>
    </>
  );
}
