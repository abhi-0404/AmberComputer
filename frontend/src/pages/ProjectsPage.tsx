import { CalendarDays, FolderKanban, MapPin, Pencil, Plus } from "lucide-react";
import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../api/client";
import { DocumentBrowser } from "../components/documents/DocumentBrowser";
import { DocumentPreview } from "../components/documents/DocumentPreview";
import { ProjectForm } from "../components/projects/ProjectForm";
import { ProcurementTables, ScheduleTable, SubmittalsTable, VendorsTable } from "../components/projects/RecordsTables";
import { Badge, DemoBadge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { ErrorState, LoadingState } from "../components/ui/States";
import { useProject } from "../context/ProjectContext";
import { formatDate } from "../lib/format";
import { useApi } from "../lib/useApi";

const TABS = [["documents", "Documents"], ["vendors", "Vendors"], ["submittals", "Submittals"],
  ["procurement", "Procurement & deliveries"], ["schedule", "Schedule"]] as const;
const STATUS_TONE = { active: "ok", planning: "ai", on_hold: "wait", completed: "neutral" } as const;

export default function ProjectsPage() {
  const { projects, project, setProjectId, reloadProjects } = useProject();
  const [params, setParams] = useSearchParams();
  const tab = params.get("tab") ?? "documents";
  const [form, setForm] = useState<"new" | "edit" | null>(null);
  const [docFromRecords, setDocFromRecords] = useState<string | null>(null);

  const detail = useApi(() => (project ? api.project(project.id) : Promise.resolve(null)), [project?.id]);
  const records = useApi(() => (project && tab !== "documents" ? api.records(project.id) : Promise.resolve(null)), [project?.id, tab]);

  const setTab = (t: string) => setParams((p) => { p.set("tab", t); p.delete("doc"); return p; });
  const p = detail.data;

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-xl font-semibold sm:text-2xl">Projects & Documents</h1>
          <p className="mt-1 text-sm text-muted">Everything Amber knows about a project: its files, vendors, submittals, orders and schedule.</p>
        </div>
        <Button onClick={() => setForm("new")}><Plus size={16} /> New project</Button>
      </div>

      {/* project picker */}
      <div className="-mx-4 overflow-x-auto px-4 sm:mx-0 sm:px-0">
        <div className="flex w-max gap-3">
          {projects.map((pr) => (
            <button key={pr.id} onClick={() => setProjectId(pr.id)} aria-pressed={pr.id === project?.id}
                    className={`w-56 rounded-xl border p-3 text-left transition-colors ${
                      pr.id === project?.id ? "border-accent bg-accent/5" : "border-line bg-card hover:bg-card-hover"}`}>
              <div className="flex items-center gap-2"><FolderKanban size={15} className="text-accent" /><span className="truncate text-sm font-medium">{pr.name}</span></div>
              <p className="mt-1 text-[11px] text-muted">{pr.code} · {pr.status.replace("_", " ")}</p>
            </button>
          ))}
        </div>
      </div>

      {detail.error && <ErrorState message={detail.error} onRetry={detail.reload} />}
      {detail.loading && !p && <LoadingState />}
      {p && (
        <>
          <Card className="p-5 sm:p-6">
            <div className="flex flex-col gap-3 md:flex-row md:items-start md:justify-between">
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-lg font-semibold">{p.name}</h2>
                  <Badge tone={STATUS_TONE[p.status as keyof typeof STATUS_TONE] ?? "neutral"}>{p.status.replace("_", " ")}</Badge>
                  {p.is_demo && <DemoBadge />}
                </div>
                <p className="mt-1 max-w-3xl text-sm text-muted">{p.description || "No description yet."}</p>
                <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
                  {p.location && <span className="inline-flex items-center gap-1"><MapPin size={12} />{p.location}</span>}
                  <span className="inline-flex items-center gap-1"><CalendarDays size={12} />{formatDate(p.start_date)} → {formatDate(p.target_completion_date)}</span>
                </div>
              </div>
              <Button variant="secondary" onClick={() => setForm("edit")}><Pencil size={15} /> Edit</Button>
            </div>
            <dl className="mt-5 grid grid-cols-3 gap-3 sm:grid-cols-7">
              {([["Documents", p.counts.documents], ["Vendors", p.counts.vendors], ["Submittals", p.counts.submittals],
                ["POs", p.counts.purchase_orders], ["Deliveries", p.counts.deliveries], ["Activities", p.counts.schedule_activities],
                ["Jobs", p.counts.jobs]] as const).map(([l, n]) => (
                <div key={l} className="rounded-lg bg-surface px-3 py-2"><dt className="text-[11px] text-muted">{l}</dt><dd className="text-lg font-semibold">{n}</dd></div>
              ))}
            </dl>
          </Card>

          <div className="-mx-4 overflow-x-auto px-4 sm:mx-0 sm:px-0" role="tablist">
            <div className="flex w-max gap-1 border-b border-line">
              {TABS.map(([k, l]) => (
                <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)}
                        className={`whitespace-nowrap border-b-2 px-3 py-2 text-sm ${tab === k ? "border-accent text-accent" : "border-transparent text-muted hover:text-ink"}`}>
                  {l}
                </button>
              ))}
            </div>
          </div>

          <Card className="p-4 sm:p-5">
            {tab === "documents" ? (
              <DocumentBrowser projectId={p.id} openId={params.get("doc")}
                               onOpenChange={(id) => setParams((q) => { if (id) q.set("doc", id); else q.delete("doc"); return q; }, { replace: true })} />
            ) : records.error ? <ErrorState message={records.error} onRetry={records.reload} />
              : !records.data ? <LoadingState /> : (
                <>
                  {tab === "vendors" && <VendorsTable r={records.data} />}
                  {tab === "submittals" && <SubmittalsTable r={records.data} onOpenDocument={setDocFromRecords} />}
                  {tab === "procurement" && <ProcurementTables r={records.data} />}
                  {tab === "schedule" && <ScheduleTable r={records.data} />}
                </>
              )}
          </Card>
          {tab !== "documents" && !records.data?.vendors.length && !p.is_demo && records.data && (
            <p className="text-xs text-muted">New projects start without records. Upload trackers and schedules under Documents so Amber can read them.</p>
          )}
        </>
      )}

      {docFromRecords && <DocumentPreview id={docFromRecords} onClose={() => setDocFromRecords(null)} />}
      {form && (
        <ProjectForm project={form === "edit" ? p ?? undefined : undefined} onClose={() => setForm(null)}
                     onSaved={async (saved) => { setForm(null); await reloadProjects(); setProjectId(saved.id); detail.reload(); }} />
      )}
    </div>
  );
}
