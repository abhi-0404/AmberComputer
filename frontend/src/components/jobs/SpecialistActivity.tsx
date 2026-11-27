import { Bot } from "lucide-react";
import type { AgentExecution, JobStep } from "../../api/types";
import { formatTime } from "../../lib/format";
import { StatusBadge } from "../ui/Badge";
import { EmptyState } from "../ui/States";
import { Disclosure } from "./Disclosure";

/** Which specialist worked on what, why it was chosen, what it got and what it returned. */
export function SpecialistActivity({ executions, steps }: { executions: AgentExecution[]; steps: JobStep[] }) {
  if (!executions.length) {
    return <EmptyState icon={Bot} title="No specialists called yet">Amber will hand steps to specialists once the plan is ready.</EmptyState>;
  }
  const stepTitle = (id: string | null) => steps.find((s) => s.id === id)?.title ?? "";
  return (
    <ul className="divide-y divide-line">
      {[...executions].reverse().map((a) => (
        <li key={a.id} className="px-5 py-3">
          <Disclosure
            summary={
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-sm font-medium text-ai">{a.specialist_name}</span>
                  <StatusBadge status={a.status === "running" ? "in_progress" : a.status} />
                  {a.confidence !== null && <span className="text-xs text-muted">{Math.round(a.confidence * 100)}% confident</span>}
                </div>
                <p className="mt-0.5 text-xs text-muted">{stepTitle(a.step_id)} · {formatTime(a.started_at)}</p>
              </div>
            }
          >
            <dl className="space-y-2 rounded-lg bg-surface p-3 text-xs">
              <div><dt className="font-semibold text-ink">Why this specialist</dt><dd className="text-muted">{a.reason_selected}</dd></div>
              <div><dt className="font-semibold text-ink">What it received</dt><dd className="text-muted">{a.input_summary}</dd></div>
              <div><dt className="font-semibold text-ink">What it returned</dt><dd className="text-muted">{a.output.summary ?? "—"}</dd></div>
              {a.output.findings && (
                <div><dt className="font-semibold text-ink">Structured result</dt>
                  <dd className="text-muted">
                    {a.output.findings.length} findings · {a.output.evidence?.length ?? 0} evidence · {a.output.missing_information?.length ?? 0} missing items · {a.output.recommendations?.length ?? 0} recommendations
                  </dd>
                </div>
              )}
            </dl>
          </Disclosure>
        </li>
      ))}
    </ul>
  );
}
