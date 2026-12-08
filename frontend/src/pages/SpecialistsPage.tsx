import { Bot, CalendarRange, Check, FileSearch, Mail, ShieldAlert, ShoppingCart, type LucideIcon } from "lucide-react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import { Badge } from "../components/ui/Badge";
import { Card } from "../components/ui/Card";
import { ErrorState, LoadingState } from "../components/ui/States";
import { timeAgo } from "../lib/format";
import { useApi } from "../lib/useApi";

const ICON: Record<string, LucideIcon> = {
  document: FileSearch, procurement: ShoppingCart, schedule: CalendarRange, communication: Mail, risk: ShieldAlert,
};

export default function SpecialistsPage() {
  const { data, error, loading, reload } = useApi(() => api.specialists(), []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold sm:text-2xl">AI Specialists</h1>
        <p className="mt-1 max-w-3xl text-sm text-muted">
          Amber is the coordinator. You give Amber the job; Amber decides which specialist handles each step,
          checks what they return, and combines the results. You don’t need to manage the specialists yourself.
        </p>
      </div>

      {/* Coordinator */}
      <Card className="flex items-start gap-4 border-accent/30 p-5">
        <span className="grid h-11 w-11 shrink-0 place-items-center rounded-xl bg-accent/10 text-accent"><Bot size={22} /></span>
        <div>
          <h2 className="font-semibold">Amber Computer <span className="text-xs font-normal text-muted">· central coordinator</span></h2>
          <p className="mt-1 text-sm text-muted">
            Understands your request, builds the plan, chooses specialists, verifies their results, asks for approval
            before irreversible actions, saves progress and writes the final report.
          </p>
        </div>
      </Card>

      {error && <ErrorState message={error} onRetry={reload} />}
      {loading && !data ? <LoadingState /> : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {data?.map((s) => {
            const Icon = ICON[s.key] ?? Bot;
            return (
              <Card key={s.key} className="flex flex-col p-5">
                <div className="flex items-start gap-3">
                  <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-ai/10 text-ai"><Icon size={19} /></span>
                  <div className="min-w-0 flex-1">
                    <h2 className="font-semibold leading-snug">{s.name}</h2>
                    <div className="flex flex-wrap gap-1.5">
                      <Badge tone={s.status === "working" ? "accent" : "neutral"}>{s.status === "working" ? "Working" : "Idle"}</Badge>
                      {s.remote && <Badge tone="ai">Separate service · {s.contract}</Badge>}
                    </div>
                  </div>
                </div>
                <p className="mt-3 text-sm text-muted">{s.purpose}</p>
                <ul className="mt-3 space-y-1">
                  {s.capabilities.map((c) => (
                    <li key={c} className="flex items-center gap-2 text-xs text-muted"><Check size={13} className="text-ok" /> {c}</li>
                  ))}
                </ul>
                <div className="mt-4 grid grid-cols-2 gap-3 border-t border-line pt-4 text-xs">
                  <div><p className="text-muted">Jobs handled</p><p className="mt-0.5 text-lg font-semibold">{s.jobs_handled}</p></div>
                  <div><p className="text-muted">Last execution</p><p className="mt-0.5">{s.last_execution ? timeAgo(s.last_execution.at) : "Never"}</p></div>
                </div>
                {s.last_execution?.summary && (
                  <div className="mt-3 rounded-lg bg-surface p-3 text-xs">
                    <p className="font-semibold text-ink">Recent output</p>
                    <p className="mt-0.5 text-muted">{s.last_execution.summary}</p>
                    <Link to={`/jobs/${s.last_execution.job_id}`} className="mt-1 inline-block text-accent hover:underline">
                      {s.last_execution.job_title ?? "Open job"} →
                    </Link>
                  </div>
                )}
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
