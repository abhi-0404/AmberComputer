import { useState } from "react";
import { Outlet, useLocation } from "react-router-dom";
import { useProject } from "../../context/ProjectContext";
import { ErrorBoundary } from "../ui/ErrorBoundary";
import { ErrorState } from "../ui/States";
import Sidebar from "./Sidebar";
import Topbar from "./Topbar";

/** The frame around every page: sidebar + top bar + the routed page (<Outlet/>). */
export default function AppLayout() {
  const [menuOpen, setMenuOpen] = useState(false);
  const { error } = useProject();
  const { pathname } = useLocation();

  return (
    <div className="flex h-full">
      <Sidebar mobileOpen={menuOpen} onClose={() => setMenuOpen(false)} />
      <div className="flex min-w-0 flex-1 flex-col">
        <Topbar onMenu={() => setMenuOpen(true)} />
        <main className="flex-1 overflow-y-auto px-4 py-6 sm:px-6 lg:px-8">
          <div className="mx-auto w-full max-w-7xl">
            {error ? <ErrorState message={error} /> : (
              <ErrorBoundary resetKey={pathname}>
                <Outlet />
              </ErrorBoundary>
            )}
          </div>
        </main>
      </div>
    </div>
  );
}
