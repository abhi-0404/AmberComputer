import { Pause, Play, RotateCcw } from "lucide-react";
import { useState } from "react";
import { api } from "../../api/client";
import type { JobListItem } from "../../api/types";
import { Button } from "../ui/Button";

/** Pause / Resume / Retry - only the actions valid for the job's current state are shown. */
export function JobActions({ job, onChanged }: { job: Pick<JobListItem, "id" | "status">; onChanged: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const act = async (fn: (id: string) => Promise<unknown>) => {
    setBusy(true);
    setError(null);
    try {
      await fn(job.id);
      onChanged();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Action failed");
    } finally {
      setBusy(false);
    }
  };

  const canPause = ["planning", "in_progress", "waiting_approval", "waiting_response", "waiting_input"].includes(job.status);
  const canResume = job.status === "paused";
  const canRetry = job.status === "failed";

  return (
    <div className="flex flex-wrap items-center gap-2">
      {canPause && (
        <Button variant="secondary" disabled={busy} onClick={() => act(api.pauseJob)} title="Amber will stop after its current action">
          <Pause size={15} /> Pause
        </Button>
      )}
      {canResume && (
        <Button disabled={busy} onClick={() => act(api.resumeJob)}>
          <Play size={15} /> Resume Job
        </Button>
      )}
      {canRetry && (
        <Button disabled={busy} onClick={() => act(api.resumeJob)} title="Retry the failed step. Completed actions are not repeated.">
          <RotateCcw size={15} /> Retry
        </Button>
      )}
      {error && <span className="text-xs text-err">{error}</span>}
    </div>
  );
}
