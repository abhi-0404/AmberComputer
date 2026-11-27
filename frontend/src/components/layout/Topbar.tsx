import { Menu } from "lucide-react";
import { useProject } from "../../context/ProjectContext";
import { LogoMark } from "../brand/Logo";
import { DemoBadge } from "../ui/Badge";
import GlobalSearch from "./GlobalSearch";
import NotificationBell from "./NotificationBell";

export default function Topbar({ onMenu }: { onMenu: () => void }) {
  const { projects, project, setProjectId, health } = useProject();

  return (
    <header className="sticky top-0 z-20 flex h-16 items-center gap-3 border-b border-line bg-bg/90 px-4 backdrop-blur sm:px-6">
      <button onClick={onMenu} className="rounded-md p-2 text-muted hover:bg-card lg:hidden" aria-label="Open menu">
        <Menu size={20} />
      </button>
      <span className="lg:hidden">
        <LogoMark size={28} />
      </span>

      {/* Project selector */}
      {projects.length > 0 && (
        <label className="flex min-w-0 items-center gap-2">
          <span className="sr-only">Current project</span>
          <select
            value={project?.id ?? ""}
            onChange={(e) => setProjectId(e.target.value)}
            className="max-w-[11rem] truncate rounded-lg border border-line bg-card px-3 py-2 text-sm text-ink sm:max-w-xs"
          >
            {projects.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </label>
      )}

      <GlobalSearch />

      <div className="ml-auto flex items-center gap-3 md:ml-0">
        {health?.demo_mode && (
          <span className="hidden sm:inline">
            <DemoBadge />
          </span>
        )}
        <NotificationBell />
        <div className="grid h-8 w-8 place-items-center rounded-full bg-ai/20 text-xs font-semibold text-ai" title="Demo user">
          AM
        </div>
      </div>
    </header>
  );
}
