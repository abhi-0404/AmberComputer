// Shares "which project is selected" and "is the server in demo mode"
// with every screen, without passing props through each component.
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api } from "../api/client";
import type { Health, Project } from "../api/types";

interface ProjectState {
  projects: Project[];
  project: Project | null;
  setProjectId: (id: string) => void;
  reloadProjects: () => Promise<void>;
  health: Health | null;
  error: string | null;
  loading: boolean;
}

const Ctx = createContext<ProjectState | null>(null);
const STORAGE_KEY = "amber.projectId";

function readStored(): string | null {
  try {
    return localStorage.getItem(STORAGE_KEY);
  } catch {
    return null;
  }
}

export function ProjectProvider({ children }: { children: ReactNode }) {
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectId, setProjectIdState] = useState<string | null>(readStored);
  const [health, setHealth] = useState<Health | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const reloadProjects = useCallback(async () => {
    try {
      const [h, ps] = await Promise.all([api.health(), api.projects()]);
      setHealth(h);
      setProjects(ps);
      setProjectIdState((cur) => (cur && ps.some((p) => p.id === cur) ? cur : ps[0]?.id ?? null));
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load projects");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    reloadProjects();
  }, [reloadProjects]);

  const setProjectId = (id: string) => {
    setProjectIdState(id);
    try {
      localStorage.setItem(STORAGE_KEY, id);
    } catch {
      /* storage unavailable - selection just won't be remembered */
    }
  };

  const project = projects.find((p) => p.id === projectId) ?? null;

  return (
    <Ctx.Provider value={{ projects, project, setProjectId, reloadProjects, health, error, loading }}>
      {children}
    </Ctx.Provider>
  );
}

export function useProject() {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useProject must be used inside <ProjectProvider>");
  return ctx;
}
