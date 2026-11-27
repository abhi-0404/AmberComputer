import { Bell, CheckCircle2, Info, ShieldCheck, TriangleAlert } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useAttention } from "../../context/AttentionContext";
import { timeAgo } from "../../lib/format";

const ICON = { approval: ShieldCheck, completed: CheckCircle2, alert: TriangleAlert, info: Info } as const;

export default function NotificationBell() {
  const { unread, items, markAllRead } = useAttention();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  // close when clicking outside or pressing Escape
  useEffect(() => {
    if (!open) return;
    const onClick = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) setOpen(false); };
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("mousedown", onClick);
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("mousedown", onClick); document.removeEventListener("keydown", onKey); };
  }, [open]);

  return (
    <div className="relative" ref={ref}>
      <button onClick={() => setOpen((o) => !o)} aria-expanded={open} aria-label={`Notifications (${unread} unread)`}
              className="relative rounded-lg p-2 text-muted hover:bg-card hover:text-ink">
        <Bell size={18} />
        {unread > 0 && (
          <span className="absolute -right-0.5 -top-0.5 grid h-4 min-w-4 place-items-center rounded-full bg-accent px-1 text-[10px] font-bold text-bg">
            {unread > 9 ? "9+" : unread}
          </span>
        )}
      </button>
      {open && (
        <div className="fixed inset-x-4 top-16 z-50 overflow-hidden rounded-xl border border-line bg-card shadow-2xl sm:absolute sm:inset-x-auto sm:right-0 sm:top-11 sm:w-96">
          <div className="flex items-center justify-between border-b border-line px-4 py-3">
            <span className="text-sm font-semibold">Notifications</span>
            {unread > 0 && <button onClick={markAllRead} className="text-xs text-accent hover:underline">Mark all read</button>}
          </div>
          <ul className="max-h-96 divide-y divide-line overflow-y-auto">
            {items.length === 0 && <li className="px-4 py-6 text-center text-sm text-muted">You’re all caught up.</li>}
            {items.map((n) => {
              const Icon = ICON[n.kind as keyof typeof ICON] ?? Info;
              return (
                <li key={n.id}>
                  <Link to={n.kind === "approval" ? "/approvals" : n.job_id ? `/job-journey?job=${n.job_id}` : "/dashboard"}
                        onClick={() => setOpen(false)}
                        className={`flex gap-3 px-4 py-3 hover:bg-card-hover ${n.is_read ? "opacity-60" : ""}`}>
                    <Icon size={16} className={`mt-0.5 shrink-0 ${n.kind === "approval" ? "text-wait" : n.kind === "completed" ? "text-ok" : n.kind === "alert" ? "text-err" : "text-ai"}`} />
                    <div className="min-w-0">
                      <p className="text-sm">{n.title}</p>
                      <p className="line-clamp-2 text-xs text-muted">{n.body}</p>
                      <p className="mt-0.5 text-[11px] text-muted/70">{timeAgo(n.created_at)}</p>
                    </div>
                  </Link>
                </li>
              );
            })}
          </ul>
        </div>
      )}
    </div>
  );
}
