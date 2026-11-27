import { ChevronDown } from "lucide-react";
import { useState, type ReactNode } from "react";

/** A row that expands to show details - keeps technical info out of the way until wanted. */
export function Disclosure({ summary, children, defaultOpen = false }: {
  summary: ReactNode;
  children: ReactNode;
  defaultOpen?: boolean;
}) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <div>
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className="flex w-full items-start gap-2 text-left"
      >
        <div className="min-w-0 flex-1">{summary}</div>
        <ChevronDown size={16} className={`mt-1 shrink-0 text-muted transition-transform ${open ? "rotate-180" : ""}`} />
      </button>
      {open && <div className="mt-3">{children}</div>}
    </div>
  );
}
