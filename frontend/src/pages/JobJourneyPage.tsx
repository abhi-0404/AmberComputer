import { ArrowRight, Hourglass, ListChecks, Route, Save, ShieldCheck } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../api/client";
import type { JobListItem } from "../api/types";
import { JobActions } from "../components/jobs/JobActions";
import { StepIcon } from "../components/jobs/StepIcon";
import { ConflictTrail } from "../components/journey/ConflictTrail";
import { SimulationPanel } from "../components/journey/SimulationPanel";
import { Timeline } from "../components/journey/Timeline";
import { StatusBadge } from "../components/ui/Badge";
import { buttonClass } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { ProgressBar } from "../components/ui/ProgressBar";
import { EmptyState, ErrorState, LoadingState } from "../components/ui/States";
import { useProject } from "../context/ProjectContext";
import { ACTIVE_STATUSES, formatDateTime, STATUS_LABEL, timeAgo } from "../lib/format";
import { useApi } from "../lib/useApi";
import { useJobStream } from "../lib/useJobStream";

const FILTERS = [
  { key: "all", label: "All Jobs" },
  { key: "in_progress", label: "In Progress" },
  { key: "waiting", label: "Waiting" },
  { key: "completed", label: "Completed" },
];

function JobPicker({ jobs, selected, onSelect }: { jobs: JobListItem[]; selected?: string; onSelect: (id: string) => void }) {
  return (
    <div className="-mx-4 overflow-x-auto px-4 pb-1 sm:mx-0 sm:px-0">
      <div className="flex w-max gap-3">
        {jobs.map((j) => (
          <button key={j.id} onClick={() => onSelect(j.id)} aria-pressed={selected === j.id}
                  className={`w-60 rounded-xl border p-3 text-left transition-colors ${
                    selected === j.id ? "border-accent bg-accent/5" : "border-line bg-card hover:bg-card-hover"}`}>
            <div className="flex items-center gap-2">
              <StepIcon status={j.status} size={16} />
              <span className="truncate text-sm font-medium">{j.title}</span>
            </div>
            <p className="mt-1 text-[11px] text-muted">{STATUS_LABEL[j.status]} · {j.steps_completed}/{j.steps_total} steps</p>
            <div className="mt-2"><ProgressBar value={j.progress} tone={j.status === "completed" ? "bg-ok" : j.status.startsWith("waiting") ? "bg-wait" : "bg-accent"} /></div>
          </button>
        ))}
      </div>
    </div>
  );
}

export default function JobJourneyPage() {
  const { health } = useProject();
  const [params, setParams] = useSearchParams();
  const [filter, setFilter] = useState("all");
  const jobs = useApi(() => api.jobs(filter), [filter]);
  const selectedId = params.get("job") ?? jobs.data?.find((j) => ACTIVE_STATUSES.includes(j.status))?.id ?? jobs.data?.[0]?.id;
  const journey = useApi(() => (selectedId ? api.journey(selectedId) : Promise.resolve(null)), [selectedId]);

  const refresh = useCallback(() => {
    journey.reload();
    jobs.reload();
  }, [journey.reload, jobs.reload]); // eslint-disable-line react-hooks/exhaustive-deps

  const j = journey.data;
  const live = useJobStream(selectedId, !!j && ACTIVE_STATUSES.includes(j.job.status), refresh);

  // keep the URL in sync so a journey can be shared/bookmarked
  useEffect(() => {
    if (selectedId && !params.get("job")) setParams({ job: selectedId }, { replace: true });
  }, [selectedId, params, setParams]);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="flex items-center gap-2 text-xl font-semibold sm:text-2xl"><Route size={22} className="text-accent" /> Job Journey</h1>
        <p className="mt-1 text-sm text-muted">Follow how Amber works, what has happened, what is happening now, and what comes next.</p>
      </div>

      {/* Job selection */}
      <div className="space-y-3">
        <div className="flex flex-wrap gap-2" role="tablist">
          {FILTERS.map((f) => (
            <button key={f.key} role="tab" aria-selected={filter === f.key} onClick={() => setFilter(f.key)}
                    className={`rounded-full border px-3 py-1.5 text-xs font-medium ${
                      filter === f.key ? "border-accent bg-accent/10 text-accent" : "border-line text-muted hover:text-ink"}`}>
              {f.label}
            </button>
          ))}
        </div>
        {jobs.data && jobs.data.length > 0 && <JobPicker jobs={jobs.data} selected={selectedId} onSelect={(id) => setParams({ job: id })} />}
      </div>

      {jobs.error && <ErrorState message={jobs.error} onRetry={jobs.reload} />}
      {jobs.data && jobs.data.length === 0 && (
        <Card>
          <EmptyState icon={Route} title="No jobs to show">
            Give Amber a job and its journey will appear here. <Link to="/new-job" className="text-accent hover:underline">New Job →</Link>
          </EmptyState>
        </Card>
      )}
      {journey.loading && !j && selectedId && <LoadingState label="Loading journey…" />}

      {j && (
        <>
          {/* Selected job */}
          <Card className="p-5 sm:p-6">
            <div className="flex flex-col gap-3 md:flex-row md:items-start md:justify-between">
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-lg font-semibold">{j.job.title}</h2>
                  <StatusBadge status={j.job.status} />
                </div>
                <p className="mt-1 text-xs text-muted">{j.job.project_name} · Started {formatDateTime(j.job.created_at)}</p>
              </div>
              <Link to={`/jobs/${j.job.id}`} className={buttonClass("secondary")}>Technical details <ArrowRight size={15} /></Link>
            </div>
            <blockquote className="mt-4 border-l-2 border-ai pl-3 text-sm text-muted">
              <span className="block text-[11px] font-semibold uppercase tracking-wide text-ai">What you asked</span>
              {j.job.instruction}
            </blockquote>
            <div className="mt-4 grid gap-4 sm:grid-cols-3">
              <div className="sm:col-span-2">
                <div className="mb-1.5 flex justify-between text-xs text-muted">
                  <span>{j.job.steps_completed} of {j.job.steps_total} steps completed</span><span>{j.job.progress}%</span>
                </div>
                <ProgressBar value={j.job.progress} tone={j.job.status === "completed" ? "bg-ok" : j.job.status.startsWith("waiting") ? "bg-wait" : "bg-accent"} />
              </div>
              <p className="flex items-center gap-1.5 text-xs text-muted sm:justify-end">
                <Save size={13} /> Saved {j.saved.saved_at ? timeAgo(j.saved.saved_at) : "—"}
              </p>
            </div>
          </Card>

          <div className="grid gap-6 lg:grid-cols-5">
            {/* Right column first on mobile: "now" is the most important thing */}
            <div className="space-y-6 lg:order-2 lg:col-span-2">
              <Card className={`p-5 ${j.now.status.startsWith("waiting") ? "border-wait/40" : ACTIVE_STATUSES.includes(j.now.status) ? "border-accent/40" : ""}`}>
                <div className="flex items-center justify-between gap-2">
                  <h2 className="text-sm font-semibold">What is Amber doing now?</h2>
                  {ACTIVE_STATUSES.includes(j.now.status) && <span className={`text-[11px] ${live ? "text-ok" : "text-muted"}`}>{live ? "● Live" : "…"}</span>}
                </div>
                <div className="mt-3 flex items-start gap-3">
                  <StepIcon status={j.now.status} size={22} />
                  <p className="text-base font-medium leading-snug">{j.now.headline}</p>
                </div>
                {j.now.detail && j.now.detail !== j.now.headline && <p className="mt-2 text-sm text-muted">{j.now.detail}</p>}
                {j.now.approvals.length > 0 && (
                  <div className="mt-4 rounded-lg bg-wait/5 p-3">
                    <p className="flex items-center gap-1.5 text-xs font-semibold text-wait"><ShieldCheck size={14} /> Needs your decision</p>
                    <ul className="mt-1.5 space-y-1 text-xs text-muted">
                      {j.now.approvals.map((a) => <li key={a.id}>• {a.title}{a.waiting_days > 0 && ` (waiting ${a.waiting_days} day${a.waiting_days > 1 ? "s" : ""})`}</li>)}
                    </ul>
                    <Link to="/approvals" className={buttonClass("primary", "mt-3 w-full")}>Review approvals</Link>
                  </div>
                )}
                {j.now.waiting_for.length > 0 && (
                  <div className="mt-4 rounded-lg bg-surface p-3">
                    <p className="flex items-center gap-1.5 text-xs font-semibold"><Hourglass size={14} className="text-wait" /> Amber is waiting for</p>
                    <ul className="mt-1.5 space-y-1 text-xs text-muted">
                      {j.now.waiting_for.map((w) => <li key={w.id}>• {w.text} — {w.waiting_days} day(s) so far{w.is_simulated && " (simulated)"}</li>)}
                    </ul>
                    <p className="mt-2 text-xs text-muted">Amber continues by itself when replies arrive. It stops waiting after 5 days and tells you who didn’t reply.</p>
                  </div>
                )}
              </Card>

              <ConflictTrail conflicts={j.conflicts ?? []} />

              <Card className="p-5">
                <h2 className="text-sm font-semibold">What happens next?</h2>
                {j.next.length ? (
                  <ol className="mt-3 space-y-3">
                    {j.next.map((n, i) => (
                      <li key={i} className="flex gap-3">
                        <span className="grid h-6 w-6 shrink-0 place-items-center rounded-full border border-line text-[11px] text-muted">{i + 1}</span>
                        <div>
                          <p className="text-sm">{n.title}</p>
                          <p className="text-xs text-muted">{n.text}</p>
                          {n.condition && <p className="mt-0.5 text-[11px] text-wait">{n.condition}</p>}
                        </div>
                      </li>
                    ))}
                  </ol>
                ) : <p className="mt-2 text-sm text-muted">Nothing - this job is finished.</p>}
                {j.next.length > 0 && <p className="mt-3 text-[11px] text-muted">This is the current plan. It can change if new information arrives.</p>}
              </Card>

              <Card className="p-5">
                <h2 className="flex items-center gap-2 text-sm font-semibold"><Save size={15} className="text-ok" /> Saved progress</h2>
                <dl className="mt-3 grid grid-cols-[auto,1fr] gap-x-4 gap-y-2 text-xs">
                  <dt className="text-muted">Last saved</dt><dd>{formatDateTime(j.saved.saved_at)}</dd>
                  <dt className="text-muted">State</dt><dd>{STATUS_LABEL[j.saved.execution_state] ?? j.saved.execution_state}</dd>
                  <dt className="text-muted">Next action</dt><dd>{j.saved.next_action || "—"}</dd>
                  <dt className="text-muted">Can resume</dt>
                  <dd>{j.saved.can_resume ? "Yes - press Resume" : j.saved.will_continue_automatically ? "Continues automatically" : j.job.status === "completed" ? "Finished" : "Running"}</dd>
                </dl>
                <p className="mt-3 text-xs text-muted">Your progress has been saved. If the app restarts, Amber continues from here and never repeats a finished action.</p>
                {j.saved.can_resume && (
                  <div className="mt-3"><JobActions job={{ id: j.job.id, status: j.job.status }} onChanged={refresh} /></div>
                )}
              </Card>

              {health?.demo_mode && <SimulationPanel jobId={j.job.id} onChanged={refresh} />}
            </div>

            <div className="space-y-6 lg:order-1 lg:col-span-3">
              {j.plan && (
                <Card className="p-5 sm:p-6">
                  <h2 className="flex items-center gap-2 text-sm font-semibold"><ListChecks size={15} className="text-accent" /> Amber’s plan</h2>
                  <p className="mt-2 text-sm text-muted">{j.plan.understanding}</p>
                  {j.plan.constraints.length > 0 && (
                    <div className="mt-3 flex flex-wrap gap-1.5">
                      {j.plan.constraints.map((c, i) => (
                        <span key={i} className="rounded-md border border-line px-2 py-0.5 text-[11px] text-muted">{c}</span>
                      ))}
                    </div>
                  )}
                  <p className="mt-3 text-[11px] text-muted">
                    Planned by {j.plan.planner.startsWith("ai:") ? `the AI planner (${j.plan.planner.slice(3)})` : "Amber’s rule-based planner"}.
                    Every step’s output is checked before the next one uses it.
                  </p>
                </Card>
              )}
              <Card className="p-5 sm:p-6">
                <h2 className="mb-5 text-sm font-semibold">The journey so far</h2>
                <Timeline entries={j.timeline} />
              </Card>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
