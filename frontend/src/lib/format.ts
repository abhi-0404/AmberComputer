/** The backend stores times in UTC, but SQLite drops the "Z" marker.
 *  Without it, JavaScript would wrongly treat the time as local time. */
export function parseUtc(iso: string): Date {
  return new Date(/[zZ]|[+-]\d\d:\d\d$/.test(iso) ? iso : `${iso}Z`);
}

export function timeAgo(iso: string): string {
  const diff = Date.now() - parseUtc(iso).getTime();
  const mins = Math.round(diff / 60000);
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins} min ago`;
  const hrs = Math.round(mins / 60);
  if (hrs < 24) return `${hrs} h ago`;
  return `${Math.round(hrs / 24)} d ago`;
}

export function formatDate(iso: string | null): string {
  if (!iso) return "—";
  // plain dates ("2026-12-01") have no time part - show them as-is, no timezone shift
  const d = iso.length === 10 ? new Date(`${iso}T00:00:00`) : parseUtc(iso);
  return d.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
}

export function formatDateTime(iso: string | null): string {
  if (!iso) return "—";
  return parseUtc(iso).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}

export function formatTime(iso: string | null): string {
  if (!iso) return "—";
  return parseUtc(iso).toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

/** Human-friendly label for a job/step status code. */
export const STATUS_LABEL: Record<string, string> = {
  planning: "Planning",
  in_progress: "In progress",
  waiting_approval: "Waiting for approval",
  waiting_response: "Waiting for response",
  waiting_input: "Waiting for your answer",
  paused: "Paused",
  failed: "Failed",
  blocked: "Blocked",
  completed: "Completed",
  upcoming: "Upcoming",
};

export const ACTIVE_STATUSES = ["planning", "in_progress", "waiting_approval", "waiting_response", "waiting_input"];
