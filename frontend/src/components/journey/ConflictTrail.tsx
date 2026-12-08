import { FileSearch, Scale, UserCheck } from "lucide-react";
import type { SpecialistConflict } from "../../api/types";
import { Card } from "../ui/Card";

/** When specialists disagree, a person should see: who said what, how Amber re-checked it, and how it was settled.
 *  Built only from recorded conflicts (backend: specialist_conflicts) - nothing here is decorative. */
export function ConflictTrail({ conflicts }: { conflicts: SpecialistConflict[] }) {
  if (!conflicts.length) return null;
  const open = conflicts.filter((c) => c.resolution === "escalated").length;
  return (
    <Card className={`p-5 ${open ? "border-wait/40" : ""}`}>
      <h2 className="flex items-center gap-2 text-sm font-semibold"><Scale size={15} className="text-wait" /> Specialists disagreed</h2>
      <p className="mt-1 text-xs text-muted">
        {conflicts.length} disagreement{conflicts.length > 1 ? "s" : ""} caught
        {open ? ` · ${open} need${open === 1 ? "s" : ""} your decision` : " · all settled by re-checking the source"}.
        Amber never passes a disagreement on silently.
      </p>
      <ul className="mt-3 space-y-4">
        {conflicts.map((c) => (
          <li key={c.id} className="rounded-lg border border-line p-3">
            <p className="text-xs font-semibold">{c.topic}: {c.subject}</p>
            <ol className="mt-2 space-y-1.5">
              {c.claims.map((cl) => (
                <li key={cl.specialist} className="text-xs">
                  <span className="font-medium text-ai">{cl.name}</span> <span className="text-muted">says {cl.says}</span>
                  {cl.basis.length > 0 && <span className="block pl-3 text-[11px] text-muted/80">because: {cl.basis.join(" ")}</span>}
                </li>
              ))}
            </ol>
            <div className="mt-2 rounded-md bg-surface p-2 text-xs">
              <p className="flex items-center gap-1.5 font-medium"><FileSearch size={12} className="text-ai" /> Amber’s re-check</p>
              <p className="mt-0.5 text-muted">{c.tie_break.method}</p>
              <p className="mt-0.5">{c.tie_break.finding}</p>
              {c.tie_break.quote && (
                <blockquote className="mt-1 border-l-2 border-ai/40 pl-2 italic text-muted">
                  “{c.tie_break.quote}”{c.tie_break.page ? ` (p.${c.tie_break.page})` : ""}
                </blockquote>
              )}
            </div>
            <p className={`mt-2 flex items-start gap-1.5 text-xs ${c.resolution === "escalated" ? "text-wait" : "text-ok"}`}>
              <UserCheck size={13} className="mt-0.5 shrink-0" />
              <span><span className="font-semibold">{c.resolution === "escalated" ? "Handed to you" : "Settled"}:</span> {c.outcome}</span>
            </p>
          </li>
        ))}
      </ul>
    </Card>
  );
}
