import { Activity, Download } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import { ActivityLog } from "../components/jobs/ActivityLog";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { EmptyState, ErrorState, LoadingState } from "../components/ui/States";
import { useApi } from "../lib/useApi";

const CATEGORIES = [
  ["", "All actions"], ["plan", "Planning"], ["search", "Searches"], ["read", "File reads"], ["tool", "Tool runs"],
  ["agent", "Specialist calls"], ["verify", "Verifications"], ["approval", "Approvals"], ["error", "Errors & retries"],
  ["system", "System"],
];
const SPECIALISTS = [
  ["", "All specialists"], ["document", "Document Intelligence"], ["procurement", "Procurement"],
  ["schedule", "Schedule Intelligence"], ["communication", "Communication"], ["risk", "Risk Intelligence"],
];
const STATUSES = [["", "Any status"], ["success", "Success"], ["failed", "Failed"], ["waiting", "Waiting"], ["info", "Info"]];
const PAGE = 50;

function Select({ label, value, onChange, options }: {
  label: string; value: string; onChange: (v: string) => void; options: string[][];
}) {
  return (
    <label className="text-xs text-muted">
      {label}
      <select value={value} onChange={(e) => onChange(e.target.value)}
              className="mt-1 block w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink">
        {options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
      </select>
    </label>
  );
}

export default function ActivityLogPage() {
  const [jobId, setJobId] = useState("");
  const [category, setCategory] = useState("");
  const [specialist, setSpecialist] = useState("");
  const [status, setStatus] = useState("");
  const [q, setQ] = useState("");
  const [limit, setLimit] = useState(PAGE);
  const jobs = useApi(() => api.jobs("all"), []);
  const { data, error, loading, reload } = useApi(
    () => api.activity({ job_id: jobId, category, specialist, status, q, limit }),
    [jobId, category, specialist, status, q, limit],
  );

  const exportCsv = () => {
    if (!data) return;
    const cols = ["timestamp", "job_title", "action_id", "action", "category", "tool_name", "specialist", "input_summary",
      "output_summary", "verification_result", "approval_status", "status", "error_details", "is_simulated"] as const;
    const esc = (v: unknown) => `"${String(v ?? "").replace(/"/g, '""')}"`;
    const csv = [cols.join(","), ...data.items.map((r) => cols.map((c) => esc(r[c])).join(","))].join("\n");
    const url = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    const a = Object.assign(document.createElement("a"), { href: url, download: "amber-activity-log.csv" });
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-xl font-semibold sm:text-2xl">Activity Log</h1>
          <p className="mt-1 max-w-3xl text-sm text-muted">
            Every action Amber takes is recorded here: what it did, which tool or specialist it used, what went in and
            came out, how it was verified, and any errors. Open a row to inspect it.
          </p>
        </div>
        <Button variant="secondary" onClick={exportCsv} disabled={!data?.items.length}><Download size={15} /> Export CSV</Button>
      </div>

      <Card className="grid gap-3 p-4 sm:grid-cols-2 lg:grid-cols-5">
        <label className="text-xs text-muted">
          Job
          <select value={jobId} onChange={(e) => { setJobId(e.target.value); setLimit(PAGE); }}
                  className="mt-1 block w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink">
            <option value="">All jobs</option>
            {jobs.data?.map((j) => <option key={j.id} value={j.id}>{j.title}</option>)}
          </select>
        </label>
        <Select label="Action" value={category} onChange={(v) => { setCategory(v); setLimit(PAGE); }} options={CATEGORIES} />
        <Select label="Specialist" value={specialist} onChange={(v) => { setSpecialist(v); setLimit(PAGE); }} options={SPECIALISTS} />
        <Select label="Status" value={status} onChange={(v) => { setStatus(v); setLimit(PAGE); }} options={STATUSES} />
        <label className="text-xs text-muted">
          Search
          <input value={q} onChange={(e) => { setQ(e.target.value); setLimit(PAGE); }} placeholder="e.g. Voltline"
                 className="mt-1 block w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink placeholder:text-muted/60" />
        </label>
      </Card>

      {error && <ErrorState message={error} onRetry={reload} />}
      <Card>
        {loading && !data ? <LoadingState /> : data && data.items.length ? (
          <>
            <div className="border-b border-line px-5 py-3 text-xs text-muted">
              Showing {data.items.length} of {data.total} actions · newest first
              {jobId && <> · <Link to={`/jobs/${jobId}`} className="text-accent hover:underline">open job</Link></>}
            </div>
            {/* ActivityLog shows newest first by reversing - our API already returns newest first */}
            <ActivityLog entries={[...data.items].reverse()} showJob />
            {data.items.length < data.total && (
              <div className="border-t border-line p-4 text-center">
                <Button variant="secondary" onClick={() => setLimit((l) => l + PAGE)}>Load more</Button>
              </div>
            )}
          </>
        ) : (
          <EmptyState icon={Activity} title="No matching actions">Try different filters, or give Amber a job.</EmptyState>
        )}
      </Card>
    </div>
  );
}
