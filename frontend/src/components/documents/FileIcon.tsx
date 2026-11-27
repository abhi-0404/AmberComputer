import { FileSpreadsheet, FileText, FileType2, Sheet, type LucideIcon } from "lucide-react";

const STYLE: Record<string, { icon: LucideIcon; cls: string; label: string }> = {
  pdf: { icon: FileText, cls: "bg-err/10 text-err", label: "PDF" },
  docx: { icon: FileType2, cls: "bg-ai/10 text-ai", label: "Word" },
  xlsx: { icon: FileSpreadsheet, cls: "bg-ok/10 text-ok", label: "Excel" },
  csv: { icon: Sheet, cls: "bg-ok/10 text-ok", label: "CSV" },
  txt: { icon: FileText, cls: "bg-line/60 text-muted", label: "Text" },
};

export function FileIcon({ format, size = 18 }: { format: string; size?: number }) {
  const s = STYLE[format] ?? STYLE.txt;
  const Icon = s.icon;
  return (
    <span className={`grid h-9 w-9 shrink-0 place-items-center rounded-lg ${s.cls}`} title={s.label}>
      <Icon size={size} />
    </span>
  );
}

export const formatLabel = (f: string) => STYLE[f]?.label ?? f.toUpperCase();

export function formatBytes(n: number): string {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(0)} KB`;
  return `${(n / 1024 / 1024).toFixed(1)} MB`;
}

export const DOC_TYPES = ["specification", "submittal", "quotation", "schedule", "tracker", "drawing", "report", "other"];
