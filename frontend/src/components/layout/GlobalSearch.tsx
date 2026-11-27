import { Briefcase, FileText, FolderKanban, Loader2, Search, Users } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../../api/client";
import type { SearchResults } from "../../api/types";
import { useProject } from "../../context/ProjectContext";

/** Top-bar search across documents (including their text), jobs, vendors and submittals. */
export default function GlobalSearch() {
  const [q, setQ] = useState("");
  const [res, setRes] = useState<SearchResults | null>(null);
  const [busy, setBusy] = useState(false);
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const navigate = useNavigate();
  const { setProjectId } = useProject();

  // Debounce: search 250 ms after the user stops typing; ignore out-of-date answers
  useEffect(() => {
    const term = q.trim();
    if (term.length < 2) { setRes(null); return; }
    let stale = false;
    const t = setTimeout(async () => {
      setBusy(true);
      try { const r = await api.search(term); if (!stale) setRes(r); } catch { if (!stale) setRes(null); }
      finally { if (!stale) setBusy(false); }
    }, 250);
    return () => { stale = true; clearTimeout(t); };
  }, [q]);

  useEffect(() => {
    const onClick = (e: MouseEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("mousedown", onClick);
    return () => document.removeEventListener("mousedown", onClick);
  }, []);

  const go = (path: string, projectId?: string) => {
    if (projectId) setProjectId(projectId);
    setOpen(false);
    setQ("");
    navigate(path);
  };
  const total = res ? res.documents.length + res.jobs.length + res.vendors.length + res.submittals.length : 0;
  const row = "flex w-full items-start gap-2 px-3 py-2 text-left hover:bg-card-hover";

  return (
    <div ref={box} className="relative ml-auto hidden max-w-sm flex-1 md:block">
      <Search size={16} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
      <input value={q} onChange={(e) => { setQ(e.target.value); setOpen(true); }} onFocus={() => setOpen(true)}
             onKeyDown={(e) => e.key === "Escape" && setOpen(false)} aria-label="Search documents, jobs, vendors and submittals"
             placeholder="Search documents, jobs, vendors…"
             className="w-full rounded-lg border border-line bg-card py-2 pl-9 pr-8 text-sm placeholder:text-muted/70 focus:border-accent focus:outline-none" />
      {busy && <Loader2 size={14} className="absolute right-3 top-1/2 -translate-y-1/2 animate-spin text-muted" />}

      {open && q.trim().length >= 2 && res && (
        <div className="absolute left-0 right-0 top-11 z-50 max-h-[70vh] overflow-y-auto rounded-xl border border-line bg-card py-1 shadow-2xl">
          {total === 0 && <p className="px-3 py-4 text-center text-sm text-muted">Nothing found for “{res.query}”.</p>}
          {res.documents.length > 0 && <p className="px-3 pt-2 text-[11px] font-semibold uppercase text-muted">Documents</p>}
          {res.documents.map((d) => (
            <button key={d.id} className={row} onClick={() => go(`/projects?tab=documents&doc=${d.id}`, d.project_id)}>
              <FileText size={15} className="mt-0.5 shrink-0 text-ai" />
              <span className="min-w-0"><span className="block truncate text-sm">{d.title}</span><span className="block truncate text-xs text-muted">{d.snippet}</span></span>
            </button>
          ))}
          {res.jobs.length > 0 && <p className="px-3 pt-2 text-[11px] font-semibold uppercase text-muted">Jobs</p>}
          {res.jobs.map((j) => (
            <button key={j.id} className={row} onClick={() => go(`/jobs/${j.id}`)}>
              <Briefcase size={15} className="mt-0.5 shrink-0 text-accent" /><span className="truncate text-sm">{j.title}</span>
            </button>
          ))}
          {res.vendors.length > 0 && <p className="px-3 pt-2 text-[11px] font-semibold uppercase text-muted">Vendors</p>}
          {res.vendors.map((v) => (
            <button key={v.id} className={row} onClick={() => go("/projects?tab=vendors", v.project_id)}>
              <Users size={15} className="mt-0.5 shrink-0 text-muted" /><span className="truncate text-sm">{v.name} <span className="text-xs text-muted">· {v.trade}</span></span>
            </button>
          ))}
          {res.submittals.length > 0 && <p className="px-3 pt-2 text-[11px] font-semibold uppercase text-muted">Submittals</p>}
          {res.submittals.map((s) => (
            <button key={s.id} className={row} onClick={() => go("/projects?tab=submittals", s.project_id)}>
              <FolderKanban size={15} className="mt-0.5 shrink-0 text-muted" /><span className="truncate text-sm">{s.number} {s.title}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
