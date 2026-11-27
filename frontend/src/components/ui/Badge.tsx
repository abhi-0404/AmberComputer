import { FlaskConical } from "lucide-react";
import type { ReactNode } from "react";
import { STATUS_LABEL } from "../../lib/format";

type Tone = "accent" | "ai" | "ok" | "wait" | "err" | "neutral";

const TONES: Record<Tone, string> = {
  accent: "bg-accent/10 text-accent border-accent/30",
  ai: "bg-ai/10 text-ai border-ai/30",
  ok: "bg-ok/10 text-ok border-ok/30",
  wait: "bg-wait/10 text-wait border-wait/30",
  err: "bg-err/10 text-err border-err/30",
  neutral: "bg-line/40 text-muted border-line",
};

export function Badge({ tone = "neutral", children }: { tone?: Tone; children: ReactNode }) {
  return (
    <span className={`inline-flex items-center gap-1 whitespace-nowrap rounded-full border px-2 py-0.5 text-xs font-medium ${TONES[tone]}`}>
      {children}
    </span>
  );
}

/** Colour rules from the design system: amber = working, yellow = waiting,
 *  green = done, red = problem, grey = not started. */
export function statusTone(status: string): Tone {
  if (status === "completed") return "ok";
  if (status === "in_progress" || status === "planning") return "accent";
  if (status.startsWith("waiting") || status === "paused") return "wait";
  if (status === "failed" || status === "blocked") return "err";
  return "neutral";
}

export function StatusBadge({ status }: { status: string }) {
  return <Badge tone={statusTone(status)}>{STATUS_LABEL[status] ?? status}</Badge>;
}

export function DemoBadge() {
  return (
    <span title="This information is sample demo data, not a real project.">
      <Badge tone="ai">
        <FlaskConical size={12} /> Demo data
      </Badge>
    </span>
  );
}
