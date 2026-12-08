import { Ban, Check, Clock, Hourglass, Loader2, MessageCircleQuestion, Network, Sparkles, X } from "lucide-react";
import type { JourneyEntry } from "../../api/types";
import { formatDateTime } from "../../lib/format";

/** Marker colours from the spec: green = done, amber = now, yellow = waiting,
 *  grey = upcoming, red = failed. Each also has its own SHAPE so it works without colour. */
function Marker({ e }: { e: JourneyEntry }) {
  const base = "relative z-10 grid shrink-0 place-items-center rounded-full";
  switch (e.status) {
    case "completed":
      return <span className={`${base} h-8 w-8 bg-ok text-bg`}><Check size={16} strokeWidth={3} /></span>;
    case "in_progress":
    case "planning":
      return (
        <span className={`${base} h-10 w-10 bg-accent text-bg ring-4 ring-accent/20`}>
          <Loader2 size={18} className="animate-spin" />
        </span>
      );
    case "waiting_approval":
      return <span className={`${base} h-10 w-10 bg-wait text-bg ring-4 ring-wait/20`}><Hourglass size={18} /></span>;
    case "waiting_response":
      return <span className={`${base} h-10 w-10 bg-wait text-bg ring-4 ring-wait/20`}><Clock size={18} /></span>;
    case "waiting_input":
      return <span className={`${base} h-10 w-10 bg-wait text-bg ring-4 ring-wait/20`}><MessageCircleQuestion size={18} /></span>;
    case "failed":
      return <span className={`${base} h-10 w-10 bg-err text-white ring-4 ring-err/20`}><X size={18} /></span>;
    case "blocked":
      return <span className={`${base} h-10 w-10 bg-err text-white`}><Ban size={18} /></span>;
    default:
      return <span className={`${base} h-8 w-8 border-2 border-dashed border-line bg-bg`} />;
  }
}

const PILL: Record<string, string> = {
  completed: "bg-ok/15 text-ok",
  in_progress: "bg-accent/15 text-accent",
  planning: "bg-accent/15 text-accent",
  waiting_approval: "bg-wait/15 text-wait",
  waiting_response: "bg-wait/15 text-wait",
  waiting_input: "bg-wait/15 text-wait",
  failed: "bg-err/15 text-err",
  blocked: "bg-err/15 text-err",
  upcoming: "bg-line/50 text-muted",
};
const PILL_TEXT: Record<string, string> = {
  completed: "Done", in_progress: "Happening now", planning: "Happening now",
  waiting_approval: "Waiting for your approval", waiting_response: "Waiting for a reply",
  waiting_input: "Waiting for your answer",
  failed: "Problem", blocked: "Blocked", upcoming: "Coming up",
};

export function Timeline({ entries }: { entries: JourneyEntry[] }) {
  return (
    <ol className="relative">
      {entries.map((e, i) => {
        const active = e.is_current || e.status.startsWith("waiting") || e.status === "failed";
        const upcoming = e.status === "upcoming";
        const last = i === entries.length - 1;
        return (
          <li key={e.key} className="relative flex gap-4 pb-6">
            {/* connecting line: solid where done, dashed for what's still ahead */}
            {!last && (
              <span aria-hidden className={`absolute left-[19px] top-10 bottom-0 w-0.5 ${
                e.status === "completed" ? "bg-ok/40" : "border-l-2 border-dashed border-line bg-transparent"}`} />
            )}
            <div className="flex w-10 justify-center"><Marker e={e} /></div>

            <div className={`min-w-0 flex-1 ${active ? "rounded-xl border p-4 " + (
              e.status === "failed" ? "border-err/40 bg-err/5" : e.status.startsWith("waiting") ? "border-wait/40 bg-wait/5"
                : "border-accent/40 bg-accent/5") : "pt-1"}`}>
              <div className="flex flex-wrap items-center gap-2">
                {/* "understood" is the starting point, not a plan step - so plan steps number 1..N,
                    matching "X of N steps completed" in the header */}
                <span className="text-xs font-semibold text-muted">{e.kind === "understood" ? "START" : `STEP ${i}`}</span>
                <span className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${PILL[e.status] ?? PILL.upcoming}`}>
                  {PILL_TEXT[e.status] ?? e.status}
                </span>
                {e.added_by_amber && (
                  <span className="inline-flex items-center gap-1 rounded-full bg-ai/15 px-2 py-0.5 text-[11px] text-ai"
                        title={`Added because ${e.added_by_amber}`}>
                    <Sparkles size={11} /> Added by Amber
                  </span>
                )}
              </div>
              <h3 className={`mt-1 font-medium ${active ? "text-base" : "text-sm"} ${upcoming ? "text-muted" : ""}`}>{e.title}</h3>
              {e.description && <p className={`mt-0.5 text-sm ${upcoming ? "text-muted/70" : "text-muted"}`}>{e.description}</p>}
              {e.added_by_amber && <p className="mt-1 text-xs text-ai">Why: {e.added_by_amber}</p>}
              {e.notes.length > 0 && (
                <ul className="mt-2 space-y-1 border-l-2 border-line pl-3">
                  {e.notes.map((n, k) => (
                    <li key={k} className="text-xs text-muted">{n.message} <span className="text-muted/60">· {formatDateTime(n.at)}</span></li>
                  ))}
                </ul>
              )}
              {e.consulted && e.consulted.length > 0 && (
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {e.consulted.map((c, k) => (
                    <span key={k} title={c.answer ?? undefined}
                          className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] ${
                            c.status === "failed" ? "border-err/40 text-err" : "border-line text-muted"}`}>
                      <Network size={11} className="shrink-0 text-ai" /> Asked {c.name}
                      <span className="text-muted/70">· {c.transport === "http" ? "separate service" : "in-process"}</span>
                      {c.status === "failed" && " · no answer"}
                    </span>
                  ))}
                </div>
              )}
              {(e.specialist || e.at) && !upcoming && (
                <p className="mt-1.5 text-[11px] text-muted/80">
                  {e.specialist && <span className="text-ai">{e.specialist}</span>}
                  {e.at && ` · ${formatDateTime(e.at)}`}
                  {e.checked && (
                    <span className={e.checked.status === "passed" ? "text-ok" : e.checked.status === "warning" ? "text-wait" : "text-err"}
                          title={e.checked.failed.length ? `Not passed: ${e.checked.failed.join(", ")}` : undefined}>
                      {` · checked by Amber: ${e.checked.summary.toLowerCase()}`}
                    </span>
                  )}
                </p>
              )}
            </div>
          </li>
        );
      })}
    </ol>
  );
}
