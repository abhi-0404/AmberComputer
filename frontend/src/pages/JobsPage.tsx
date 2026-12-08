import { BriefcaseBusiness, PlusCircle } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import { JobCard } from "../components/jobs/JobCard";
import { buttonClass } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { EmptyState, ErrorState, LoadingState } from "../components/ui/States";
import { ACTIVE_STATUSES } from "../lib/format";
import { useApi } from "../lib/useApi";

const FILTERS = [
  { key: "all", label: "All Jobs" },
  { key: "in_progress", label: "In Progress" },
  { key: "waiting_approval", label: "Waiting for Approval" },
  { key: "waiting_response", label: "Waiting for Response" },
  { key: "waiting_input", label: "Waiting for Your Answer" },
  { key: "paused", label: "Paused" },
  { key: "failed", label: "Failed" },
  { key: "completed", label: "Completed" },
];

export default function JobsPage() {
  const [filter, setFilter] = useState("all");
  const { data, error, loading, reload } = useApi(() => api.jobs(filter), [filter]);

  // While any job is running, refresh the list every few seconds.
  const anyActive = data?.some((j) => ACTIVE_STATUSES.includes(j.status) && !j.status.startsWith("waiting"));
  useEffect(() => {
    if (!anyActive) return;
    const t = setInterval(reload, 3000);
    return () => clearInterval(t);
  }, [anyActive, reload]);

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-xl font-semibold sm:text-2xl">My Jobs</h1>
          <p className="mt-1 text-sm text-muted">Every job Amber is handling or has finished.</p>
        </div>
        <Link to="/new-job" className={buttonClass("primary")}><PlusCircle size={16} /> New Job</Link>
      </div>

      <div className="-mx-4 overflow-x-auto px-4 sm:mx-0 sm:px-0" role="tablist" aria-label="Filter jobs">
        <div className="flex w-max gap-2">
          {FILTERS.map((f) => (
            <button
              key={f.key}
              role="tab"
              aria-selected={filter === f.key}
              onClick={() => setFilter(f.key)}
              className={`whitespace-nowrap rounded-full border px-3 py-1.5 text-xs font-medium transition-colors ${
                filter === f.key ? "border-accent bg-accent/10 text-accent" : "border-line text-muted hover:text-ink"
              }`}
            >
              {f.label}
            </button>
          ))}
        </div>
      </div>

      {error && <ErrorState message={error} onRetry={reload} />}
      {loading && !data ? (
        <LoadingState label="Loading jobs…" />
      ) : data && data.length > 0 ? (
        <div className="grid gap-4 lg:grid-cols-2">
          {data.map((j) => <JobCard key={j.id} job={j} onChanged={reload} />)}
        </div>
      ) : (
        <Card>
          <EmptyState icon={BriefcaseBusiness} title={filter === "all" ? "No jobs yet" : "No jobs match this filter"}>
            {filter === "all" ? "Give Amber its first job - describe the work in plain English." : "Try another filter."}
          </EmptyState>
        </Card>
      )}
    </div>
  );
}
