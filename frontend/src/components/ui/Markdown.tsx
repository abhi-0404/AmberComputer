import type { ReactNode } from "react";

/** Tiny, safe Markdown renderer for Amber's reports (headings, quotes, bullets,
 *  **bold**, _italic_). It builds React elements - never raw HTML - so text
 *  from documents can't inject scripts. */
function inline(text: string): ReactNode[] {
  return text.split(/(\*\*[^*]+\*\*|_[^_]+_)/g).map((part, i) => {
    if (part.startsWith("**") && part.endsWith("**")) return <strong key={i} className="text-ink">{part.slice(2, -2)}</strong>;
    if (part.startsWith("_") && part.endsWith("_") && part.length > 2) return <em key={i} className="text-muted">{part.slice(1, -1)}</em>;
    return part;
  });
}

export function Markdown({ source }: { source: string }) {
  const out: ReactNode[] = [];
  let list: string[] = [];
  const flush = () => {
    if (list.length) {
      out.push(
        <ul key={`ul${out.length}`} className="my-2 list-disc space-y-1 pl-5 text-muted marker:text-line">
          {list.map((l, i) => <li key={i}>{inline(l)}</li>)}
        </ul>,
      );
      list = [];
    }
  };
  source.split("\n").forEach((raw, i) => {
    const line = raw.trimEnd();
    if (/^\s*- /.test(line)) return void list.push(line.replace(/^\s*- /, ""));
    flush();
    if (line.startsWith("# ")) out.push(<h2 key={i} className="mb-1 text-lg font-semibold">{line.slice(2)}</h2>);
    else if (line.startsWith("## ")) out.push(<h3 key={i} className="mt-5 mb-1 text-sm font-semibold uppercase tracking-wide text-accent">{line.slice(3)}</h3>);
    else if (line.startsWith("> ")) out.push(<blockquote key={i} className="border-l-2 border-ai pl-3 text-muted italic">{line.slice(2)}</blockquote>);
    else if (line.trim()) out.push(<p key={i} className="mt-1 text-muted">{inline(line)}</p>);
  });
  flush();
  return <div className="text-sm leading-relaxed">{out}</div>;
}
