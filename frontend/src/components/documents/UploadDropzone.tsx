import { CheckCircle2, Loader2, UploadCloud, XCircle } from "lucide-react";
import { useRef, useState, type DragEvent } from "react";
import { api } from "../../api/client";
import type { DocumentDetail } from "../../api/types";

const ACCEPT = ".pdf,.docx,.xlsx,.csv,.txt";
const MAX_MB = 20;

interface Item { name: string; state: "uploading" | "done" | "error"; message?: string }

/** Drag-and-drop (or click) upload. Each file shows its own progress and result.
 *  The server re-checks type and size - this check just saves a wasted upload. */
export function UploadDropzone({ projectId, purpose = "library", onUploaded, compact = false }: {
  projectId: string; purpose?: "library" | "job_attachment"; onUploaded: (doc: DocumentDetail) => void; compact?: boolean;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const [items, setItems] = useState<Item[]>([]);

  const upload = async (files: FileList | null) => {
    if (!files?.length) return;
    for (const file of Array.from(files)) {
      const ext = file.name.split(".").pop()?.toLowerCase() ?? "";
      const set = (patch: Partial<Item>) =>
        setItems((list) => list.map((i) => (i.name === file.name ? { ...i, ...patch } : i)));
      setItems((list) => [...list.filter((i) => i.name !== file.name), { name: file.name, state: "uploading" }]);
      if (!ACCEPT.includes(`.${ext}`)) { set({ state: "error", message: "Unsupported type - use PDF, DOCX, XLSX, CSV or TXT" }); continue; }
      if (file.size > MAX_MB * 1024 * 1024) { set({ state: "error", message: `Larger than ${MAX_MB} MB` }); continue; }
      try {
        const doc = await api.uploadDocument(projectId, file, { purpose });
        set({ state: "done", message: doc.meta.warning ?? `${doc.meta.characters ?? 0} characters read` });
        onUploaded(doc);
      } catch (e) {
        set({ state: "error", message: e instanceof Error ? e.message : "Upload failed" });
      }
    }
    if (input.current) input.current.value = ""; // allow re-selecting the same file
  };

  const onDrop = (e: DragEvent) => { e.preventDefault(); setOver(false); upload(e.dataTransfer.files); };

  return (
    <div>
      <button type="button" onClick={() => input.current?.click()}
              onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={onDrop}
              className={`flex w-full flex-col items-center justify-center gap-1 rounded-xl border-2 border-dashed text-center transition-colors ${
                compact ? "px-3 py-3" : "px-4 py-8"} ${over ? "border-accent bg-accent/5" : "border-line hover:border-accent/50"}`}>
        <UploadCloud size={compact ? 18 : 26} className="text-accent" />
        <span className="text-sm">{compact ? "Attach files" : "Drop files here or click to upload"}</span>
        <span className="text-xs text-muted">PDF, Word, Excel, CSV or text · up to {MAX_MB} MB each</span>
      </button>
      <input ref={input} type="file" accept={ACCEPT} multiple hidden onChange={(e) => upload(e.target.files)} />
      {items.length > 0 && (
        <ul className="mt-2 space-y-1" aria-live="polite">
          {items.map((i) => (
            <li key={i.name} className="flex items-start gap-2 text-xs">
              {i.state === "uploading" && <Loader2 size={14} className="mt-0.5 shrink-0 animate-spin text-accent" />}
              {i.state === "done" && <CheckCircle2 size={14} className="mt-0.5 shrink-0 text-ok" />}
              {i.state === "error" && <XCircle size={14} className="mt-0.5 shrink-0 text-err" />}
              <span className="min-w-0 break-words"><span className="text-ink">{i.name}</span>
                {i.message && <span className={i.state === "error" ? " text-err" : " text-muted"}> — {i.message}</span>}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
