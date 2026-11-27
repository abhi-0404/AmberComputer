import { CalendarDays, FolderKanban } from "lucide-react";
import { Link } from "react-router-dom";
import type { JobListItem } from "../../api/types";
import { formatDate, timeAgo } from "../../lib/format";
import { DemoBadge, StatusBadge } from "../ui/Badge";
import { buttonClass } from "../ui/Button";
import { Card } from "../ui/Card";
import { ProgressBar } from "../ui/ProgressBar";
import { JobActions } from "./JobActions";
import { StepIcon } from "./StepIcon";

export function JobCard({ job, onChanged }: { job: JobListItem; onChanged: () => void }) {
  const barTone = job.status === "completed" ? "bg-ok" : job.status === "failed" ? "bg-err"
    : job.status.startsWith("waiting") || job.status === "paused" ? "bg-wait" : "bg-accent";
  return (
    <Card className="flex flex-col p-5">
      <div className="flex items-start gap-3">
        <span className="mt-0.5"><StepIcon status={job.status} /></span>
        <div className="min-w-0 flex-1">
          <Link to={`/jobs/${job.id}`} className="block font-medium leading-snug hover:text-accent">{job.title}</Link>
          <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted">
            <span className="inline-flex items-center gap-1"><FolderKanban size={13} />{job.project_name}</span>
            <span className="inline-flex items-center gap-1"><CalendarDays size={13} />Created {formatDate(job.created_at)}</span>
            {job.is_demo && <DemoBadge />}
          </div>
        </div>
        <StatusBadge status={job.status} />
      </div>

      <p className="mt-3 line-clamp-2 text-sm text-muted">{job.status_message}</p>

      <div className="mt-4">
        <div className="mb-1.5 flex justify-between text-xs text-muted">
          <span>{job.steps_completed} of {job.steps_total} steps</span>
          <span>{job.progress}%</span>
        </div>
        <ProgressBar value={job.progress} tone={barTone} />
      </div>

      <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-line pt-4">
        <span className="text-xs text-muted">Updated {timeAgo(job.updated_at)}</span>
        <div className="flex flex-wrap gap-2">
          <JobActions job={job} onChanged={onChanged} />
          <Link to={`/jobs/${job.id}`} className={buttonClass("secondary")}>View Details</Link>
        </div>
      </div>
    </Card>
  );
}
