import { AlertTriangle, Loader2, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

export function EmptyState({ icon: Icon, title, children }: { icon: LucideIcon; title: string; children?: ReactNode }) {
  return (
    <div className="flex flex-col items-center px-6 py-10 text-center">
      <div className="mb-3 grid h-11 w-11 place-items-center rounded-full bg-surface text-muted">
        <Icon size={20} />
      </div>
      <p className="text-sm font-medium text-ink">{title}</p>
      {children && <div className="mt-1 max-w-sm text-xs text-muted">{children}</div>}
    </div>
  );
}

export function LoadingState({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="flex items-center justify-center gap-2 py-10 text-sm text-muted">
      <Loader2 size={16} className="animate-spin" /> {label}
    </div>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="flex items-start gap-3 rounded-xl border border-err/30 bg-err/5 p-4 text-sm">
      <AlertTriangle size={18} className="mt-0.5 shrink-0 text-err" />
      <div>
        <p className="font-medium text-ink">Something went wrong</p>
        <p className="mt-0.5 text-muted">{message}</p>
        {onRetry && (
          <button onClick={onRetry} className="mt-2 text-accent hover:underline">
            Try again
          </button>
        )}
      </div>
    </div>
  );
}
