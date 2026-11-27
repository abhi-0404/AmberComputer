import { useState, type FormEvent } from "react";
import { api } from "../../api/client";
import type { Project, ProjectDetail } from "../../api/types";
import { Button } from "../ui/Button";
import { Modal } from "../ui/Modal";

const STATUSES = [["planning", "Planning"], ["active", "Active"], ["on_hold", "On hold"], ["completed", "Completed"]];
const field = "mt-1 block w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm focus:border-accent focus:outline-none";

/** Create a new project, or edit an existing one (code can't change after creation). */
export function ProjectForm({ project, onClose, onSaved }: {
  project?: Project; onClose: () => void; onSaved: (p: ProjectDetail) => void;
}) {
  const [v, setV] = useState({
    name: project?.name ?? "", code: project?.code ?? "", description: project?.description ?? "",
    location: project?.location ?? "", status: project?.status ?? "planning",
    start_date: project?.start_date ?? "", target_completion_date: project?.target_completion_date ?? "",
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const set = (k: keyof typeof v) => (e: { target: { value: string } }) => setV((s) => ({ ...s, [k]: e.target.value }));

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const body = { ...v, start_date: v.start_date || null, target_completion_date: v.target_completion_date || null };
    try {
      const saved = project
        ? await api.updateProject(project.id, (({ code: _c, ...rest }) => rest)(body))
        : await api.createProject(body);
      onSaved(saved);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save");
      setBusy(false);
    }
  };

  return (
    <Modal title={project ? `Edit ${project.name}` : "New project"} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4 p-5">
        <div className="grid gap-4 sm:grid-cols-3">
          <label className="text-xs text-muted sm:col-span-2">Project name *
            <input required minLength={2} maxLength={120} value={v.name} onChange={set("name")} className={field} placeholder="e.g. Harbour View Tower" />
          </label>
          <label className="text-xs text-muted">Code *
            <input required minLength={2} maxLength={20} value={v.code} onChange={set("code")} disabled={!!project}
                   className={`${field} uppercase disabled:opacity-60`} placeholder="HVT" />
          </label>
        </div>
        <label className="block text-xs text-muted">Description
          <textarea rows={3} maxLength={2000} value={v.description} onChange={set("description")} className={field} />
        </label>
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="text-xs text-muted">Location<input maxLength={200} value={v.location} onChange={set("location")} className={field} /></label>
          <label className="text-xs text-muted">Status
            <select value={v.status} onChange={set("status")} className={field}>
              {STATUSES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
            </select>
          </label>
          <label className="text-xs text-muted">Start date<input type="date" value={v.start_date} onChange={set("start_date")} className={`${field} [color-scheme:dark]`} /></label>
          <label className="text-xs text-muted">Target completion<input type="date" value={v.target_completion_date} onChange={set("target_completion_date")} className={`${field} [color-scheme:dark]`} /></label>
        </div>
        {error && <p className="text-sm text-err">{error}</p>}
        <div className="flex justify-end gap-2">
          <Button type="button" variant="ghost" onClick={onClose}>Cancel</Button>
          <Button type="submit" disabled={busy}>{busy ? "Saving…" : project ? "Save changes" : "Create project"}</Button>
        </div>
      </form>
    </Modal>
  );
}
