import type { ReactElement } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import AppLayout from "./components/layout/AppLayout";
import ActivityLogPage from "./pages/ActivityLogPage";
import ApprovalsPage from "./pages/ApprovalsPage";
import JobJourneyPage from "./pages/JobJourneyPage";
import { NAV_ITEMS } from "./components/layout/navItems";
import ComingSoonPage from "./pages/ComingSoonPage";
import DashboardPage from "./pages/DashboardPage";
import JobWorkspacePage from "./pages/JobWorkspacePage";
import JobsPage from "./pages/JobsPage";
import NewJobPage from "./pages/NewJobPage";
import ProjectsPage from "./pages/ProjectsPage";
import SettingsPage from "./pages/SettingsPage";
import SpecialistsPage from "./pages/SpecialistsPage";

const BUILT: Record<string, ReactElement> = {
  "/dashboard": <DashboardPage />,
  "/new-job": <NewJobPage />,
  "/jobs": <JobsPage />,
  "/specialists": <SpecialistsPage />,
  "/approvals": <ApprovalsPage />,
  "/job-journey": <JobJourneyPage />,
  "/activity": <ActivityLogPage />,
  "/projects": <ProjectsPage />,
  "/settings": <SettingsPage />,
};

export default function App() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route index element={<Navigate to="/dashboard" replace />} />
        {/* Screens not built yet show an honest "built in Phase N" page */}
        {NAV_ITEMS.map((n) => (
          <Route key={n.to} path={n.to} element={BUILT[n.to] ?? <ComingSoonPage item={n} />} />
        ))}
        <Route path="/jobs/:id" element={<JobWorkspacePage />} />
        <Route path="*" element={<Navigate to="/dashboard" replace />} />
      </Route>
    </Routes>
  );
}
