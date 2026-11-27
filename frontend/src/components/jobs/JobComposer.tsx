import { CalendarDays, Database, Paperclip, Sparkles } from "lucide-react";
import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../../api/client";
import { useProject } from "../../context/ProjectContext";
import { UploadDropzone } from "../documents/UploadDropzone";
import { Button } from "../ui/Button";

export const EXAMPLES = [
  "Find all submittals that are more than seven days overdue, identify the responsible vendors, prepare follow-up emails, and identify schedule risks.",
  "Review the switchgear procurement package, compare supplier quotations, check the technical specifications, identify missing information, and prepare a purchase recommendation.",
  "Review the project schedule, identify activities affected by delayed equipment deliveries, analyse dependencies, and prepare a recovery recommendation.",
];

const SOURCES = ["Project documents", "Submittal tracker", "Purchase orders & deliveries", "Master schedule", "Quotations", "Mailbox (mock)"];

/** The "give Amber a job" form. `compact` is the dashboard version. */
export function JobComposer({ compact = false }: { compact?: boolean }) {
  const { projects, project, setProjectId } = useProject();
  const navigate = useNavigate();
  const [instruction, setInstruction] = useState("");
  const [deadline, setDeadline] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [attachments, setAttachments] = useState<{ id: string; title: string }[]>([]);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!project) return;
    setBusy(true);
    setError(null);
    try {
      const job = await api.createJob({ instruction, project_id: project.id, deadline: deadline || null,
                                        attachment_ids: attachments.map((a) => a.id) });
      navigate(`/jobs/${job.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start the job");
      setBusy(false);
    }
  };

  const tooShort = instruction.trim().length < 10;

  return (
    <form onSubmit={submit} className="space-y-4">
      <div>
        <label htmlFor={compact ? "quick-job" : "instruction"} className={compact ? "text-sm font-semibold" : "sr-only"}>
          {compact ? "Quick job" : "Instruction"}
        </label>
        <textarea
          id={compact ? "quick-job" : "instruction"}
          value={instruction}
          onChange={(e) => setInstruction(e.target.value)}
          rows={compact ? 3 : 6}
          maxLength={4000}
          placeholder="What would you like Amber to take care of today?"
          className={`${compact ? "mt-3" : ""} w-full resize-y rounded-lg border border-line bg-surface p-3 text-sm leading-relaxed placeholder:text-muted/70 focus:border-accent focus:outline-none`}
        />
      </div>

      {!compact && (
        <div>
          <p className="mb-2 text-xs font-medium text-muted">Try an example</p>
          <div className="flex flex-col gap-2">
            {EXAMPLES.map((ex) => (
              <button
                type="button"
                key={ex}
                onClick={() => setInstruction(ex)}
                className="rounded-lg border border-line bg-surface px-3 py-2 text-left text-xs text-muted transition-colors hover:border-accent/50 hover:text-ink"
              >
                {ex}
              </button>
            ))}
          </div>
        </div>
      )}

      <div className={`grid gap-3 ${compact ? "sm:grid-cols-2" : "sm:grid-cols-3"}`}>
        <label className="text-xs text-muted">
          Project
          <select
            value={project?.id ?? ""}
            onChange={(e) => setProjectId(e.target.value)}
            className="mt-1 block w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink"
          >
            {projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
          </select>
        </label>
        <label className="text-xs text-muted">
          <span className="inline-flex items-center gap-1"><CalendarDays size={13} /> Deadline (optional)</span>
          <input
            type="date"
            value={deadline}
            onChange={(e) => setDeadline(e.target.value)}
            className="mt-1 block w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink [color-scheme:dark]"
          />
        </label>
        {!compact && project && (
          <div className="text-xs text-muted">
            <span className="mb-1 inline-flex items-center gap-1"><Paperclip size={13} /> Attachments (optional)</span>
            <UploadDropzone compact projectId={project.id} purpose="job_attachment"
                            onUploaded={(d) => setAttachments((a) => [...a, { id: d.id, title: d.title }])} />
          </div>
        )}
      </div>

      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex flex-wrap items-center gap-1.5 text-xs text-muted">
          <Database size={13} /> <span>Amber can use:</span>
          {SOURCES.map((s) => (
            <span key={s} className="rounded-full border border-line px-2 py-0.5">{s}</span>
          ))}
        </div>
        <Button type="submit" disabled={busy || tooShort || !project} className="shrink-0">
          <Sparkles size={16} /> {busy ? "Starting…" : "Start Job"}
        </Button>
      </div>
      {attachments.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {attachments.map((a) => (
            <span key={a.id} className="inline-flex items-center gap-1 rounded-full border border-ai/40 bg-ai/10 px-2 py-0.5 text-xs text-ai">
              <Paperclip size={12} /> {a.title}
              <button type="button" aria-label={`Remove ${a.title}`} onClick={() => setAttachments((l) => l.filter((x) => x.id !== a.id))}
                      className="ml-0.5 rounded hover:text-ink">×</button>
            </span>
          ))}
        </div>
      )}
      {error && <p className="text-sm text-err">{error}</p>}
      <p className="text-xs text-muted">
        You don’t need to pick a job type. Amber works out the steps itself, and asks before sending anything.
      </p>
    </form>
  );
}
