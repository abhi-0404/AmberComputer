import { Download, ExternalLink, Link2, Trash2 } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../api/client";
import { formatDateTime } from "../../lib/format";
import { useApi } from "../../lib/useApi";
import { Badge, DemoBadge } from "../ui/Badge";
import { Button } from "../ui/Button";
import { Modal } from "../ui/Modal";
import { ErrorState, LoadingState } from "../ui/States";
import { formatBytes, formatLabel } from "./FileIcon";

/** Highlights every occurrence of `term` in the text (built as React nodes, never raw HTML). */
function Highlighted({ text, term }: { text: string; term?: string }) {
  if (!term || term.length < 2) return <>{text}</>;
  const parts = text.split(new RegExp(`(${term.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")})`, "gi"));
  return <>{parts.map((p, i) => (p.toLowerCase() === term.toLowerCase() ? <mark key={i} className="rounded bg-accent/30 text-ink">{p}</mark> : p))}</>;
}

export function DocumentPreview({ id, highlight, onClose, onDeleted }: {
  id: string; highlight?: string; onClose: () => void; onDeleted?: () => void;
}) {
  const { data: d, error, loading } = useApi(() => api.document(id), [id]);
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [delError, setDelError] = useState<string | null>(null);

  const remove = async () => {
    setBusy(true);
    try {
      await api.deleteDocument(id);
      onDeleted?.();
      onClose();
    } catch (e) {
      setDelError(e instanceof Error ? e.message : "Delete failed");
      setBusy(false);
    }
  };

  const m = d?.meta;
  const shape = m && [m.pages && `${m.pages} page(s)`, m.sheets && `${Object.keys(m.sheets).length} sheet(s)`,
    m.rows && `${m.rows} rows`, m.tables && `${m.tables} table(s)`, m.characters && `${m.characters.toLocaleString()} characters`]
    .filter(Boolean).join(" · ");

  return (
    <Modal title={d?.title ?? "Document"} onClose={onClose} wide>
      {loading && !d && <LoadingState />}
      {error && <div className="p-5"><ErrorState message={error} /></div>}
      {d && (
        <div className="space-y-5 p-5">
          <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
            <Badge tone="neutral">{formatLabel(d.file_format)}</Badge>
            <Badge tone="neutral">{d.doc_type}</Badge>
            {d.source === "job_attachment" && <Badge tone="ai">Job attachment</Badge>}
            {d.is_demo && <DemoBadge />}
            <span>{d.filename} · {formatBytes(d.size_bytes)} · added {formatDateTime(d.uploaded_at)}</span>
          </div>
          {shape && <p className="text-xs text-muted">Amber extracted: {shape}{m?.truncated && " (truncated for search)"}</p>}
          {m?.warning && <p className="rounded-lg bg-wait/10 p-2 text-xs text-wait">{m.warning}</p>}

          <div className="flex flex-wrap gap-2">
            {d.has_file && (
              <a href={api.documentFileUrl(d.id)} target="_blank" rel="noreferrer"
                 className="inline-flex items-center gap-2 rounded-lg border border-line bg-surface px-3 py-2 text-sm hover:bg-card-hover">
                {["pdf", "txt", "csv"].includes(d.file_format) ? <><ExternalLink size={15} /> Open original</> : <><Download size={15} /> Download original</>}
              </a>
            )}
            {!d.is_demo && !confirming && (
              <Button variant="ghost" onClick={() => setConfirming(true)}><Trash2 size={15} /> Delete</Button>
            )}
          </div>
          {confirming && (
            <div role="alertdialog" className="rounded-lg border border-err/40 bg-err/5 p-4 text-sm">
              <p className="font-medium">Delete “{d.filename}”?</p>
              <p className="mt-1 text-xs text-muted">The file and its extracted text are removed permanently. Jobs that already used it keep their recorded results.</p>
              <div className="mt-3 flex gap-2">
                <Button variant="ghost" onClick={() => setConfirming(false)} disabled={busy}>Cancel</Button>
                <Button onClick={remove} disabled={busy} className="!bg-err !text-white">{busy ? "Deleting…" : "Delete permanently"}</Button>
              </div>
              {delError && <p className="mt-2 text-xs text-err">{delError}</p>}
            </div>
          )}

          <div>
            <p className="mb-1.5 text-xs font-semibold">Source references</p>
            {d.used_in.length || d.attached_to.length ? (
              <ul className="space-y-1 text-xs">
                {d.attached_to.map((a) => (
                  <li key={`a${a.job_id}`}><Link2 size={12} className="mr-1 inline text-ai" />Attached to <Link className="text-accent hover:underline" to={`/jobs/${a.job_id}`}>{a.job_title}</Link></li>
                ))}
                {d.used_in.map((u, i) => (
                  <li key={i}><Link2 size={12} className="mr-1 inline text-ai" />Used as evidence in <Link className="text-accent hover:underline" to={`/jobs/${u.job_id}`}>{u.job_title}</Link> · {u.step_title}</li>
                ))}
              </ul>
            ) : <p className="text-xs text-muted">No job has used this document yet.</p>}
          </div>

          <div>
            <p className="mb-1.5 text-xs font-semibold">Extracted text {d.text_truncated && <span className="font-normal text-muted">(first 20,000 characters)</span>}</p>
            <pre className="max-h-[45vh] overflow-auto whitespace-pre-wrap break-words rounded-lg border border-line bg-surface p-3 font-mono text-xs leading-relaxed text-muted">
              {d.text ? <Highlighted text={d.text} term={highlight} /> : "No text could be extracted."}
            </pre>
          </div>
        </div>
      )}
    </Modal>
  );
}
