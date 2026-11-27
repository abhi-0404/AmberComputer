import {
  Bot, CheckCheck, FileText, Info, ListChecks, Search, ShieldCheck, TriangleAlert, Wrench, type LucideIcon,
} from "lucide-react";
import type { ActivityEntry } from "../../api/types";
import { formatDateTime, formatTime } from "../../lib/format";
import { Badge } from "../ui/Badge";
import { EmptyState } from "../ui/States";
import { Disclosure } from "./Disclosure";

const ICONS: Record<string, LucideIcon> = {
  plan: ListChecks, search: Search, read: FileText, tool: Wrench, agent: Bot,
  verify: CheckCheck, approval: ShieldCheck, error: TriangleAlert, system: Info, info: Info,
};

/** Every recorded action, newest first. Expand a row to see its inputs and outputs. */
export function ActivityLog({ entries, max, showJob = false }: {
  entries: (ActivityEntry & { job_title?: string | null })[]; max?: number; showJob?: boolean;
}) {
  if (!entries.length) return <EmptyState icon={Info} title="No activity yet" />;
  const rows = [...entries].reverse().slice(0, max);
  return (
    <ul className="divide-y divide-line">
      {rows.map((a) => {
        const Icon = ICONS[a.category] ?? Info;
        const tone = a.status === "failed" ? "text-err" : a.category === "agent" ? "text-ai"
          : a.category === "verify" ? "text-ok" : a.status === "waiting" ? "text-wait" : "text-muted";
        const hasDetails = a.input_summary || a.output_summary || a.error_details || a.tool_name;
        const summary = (
          <div className="flex items-start gap-2.5">
            <Icon size={15} className={`mt-0.5 shrink-0 ${tone}`} />
            <div className="min-w-0 flex-1">
              <p className="text-sm">{a.action}</p>
              <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[11px] text-muted">
                <span>{showJob ? formatDateTime(a.timestamp) : formatTime(a.timestamp)}</span>
                {showJob && a.job_title && <span className="max-w-[14rem] truncate">· {a.job_title}</span>}
                {a.specialist && showJob && <span>· {a.specialist}</span>}
                {a.tool_name && <span>· {a.tool_name}</span>}
                {a.is_simulated && <Badge tone="ai">Simulated</Badge>}
                {a.status === "failed" && <Badge tone="err">Failed</Badge>}
                {a.verification_result && <Badge tone={a.verification_result === "passed" ? "ok" : "wait"}>{a.verification_result}</Badge>}
              </div>
            </div>
          </div>
        );
        return (
          <li key={a.id} className="px-5 py-3">
            {hasDetails ? (
              <Disclosure summary={summary}>
                <dl className="space-y-1.5 rounded-lg bg-surface p-3 text-xs">
                  {a.specialist && <div><dt className="inline font-semibold">Specialist: </dt><dd className="inline text-muted">{a.specialist}</dd></div>}
                  {a.tool_name && <div><dt className="inline font-semibold">Tool: </dt><dd className="inline text-muted">{a.tool_name}</dd></div>}
                  {a.input_summary && <div><dt className="font-semibold">Input</dt><dd className="break-words text-muted">{a.input_summary}</dd></div>}
                  {a.output_summary && <div><dt className="font-semibold">Output</dt><dd className="break-words text-muted">{a.output_summary}</dd></div>}
                  {a.error_details && <div><dt className="font-semibold text-err">Error</dt><dd className="break-words text-err">{a.error_details}</dd></div>}
                  {a.action_id && <div className="text-[10px] text-muted/70">Action ID: {a.action_id}</div>}
                </dl>
              </Disclosure>
            ) : summary}
          </li>
        );
      })}
    </ul>
  );
}
