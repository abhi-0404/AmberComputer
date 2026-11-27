import type { ReactNode } from "react";
import type { ProjectRecords } from "../../api/types";
import { formatDate } from "../../lib/format";
import { Badge } from "../ui/Badge";
import { EmptyState } from "../ui/States";
import { Inbox } from "lucide-react";

/** A table that scrolls sideways INSIDE its own box on phones (never the whole page). */
function Table({ head, children, empty }: { head: string[]; children: ReactNode[]; empty: string }) {
  if (!children.length) return <EmptyState icon={Inbox} title={empty} />;
  return (
    <div className="overflow-x-auto rounded-xl border border-line">
      <table className="w-full min-w-[40rem] text-left text-sm">
        <thead className="bg-surface text-xs text-muted">
          <tr>{head.map((h) => <th key={h} className="whitespace-nowrap px-3 py-2.5 font-medium">{h}</th>)}</tr>
        </thead>
        <tbody className="divide-y divide-line">{children}</tbody>
      </table>
    </div>
  );
}

const td = "px-3 py-2.5 align-top";
const money = (n: number, c: string) => `${c} ${n.toLocaleString()}`;

export function VendorsTable({ r }: { r: ProjectRecords }) {
  return (
    <Table head={["Vendor", "Trade", "Contact", "Open submittals"]} empty="No vendors yet">
      {r.vendors.map((v) => (
        <tr key={v.id}>
          <td className={`${td} font-medium`}>{v.name}</td>
          <td className={`${td} text-muted`}>{v.trade}</td>
          <td className={`${td} text-muted`}>{v.contact_name}<br /><span className="text-xs">{v.contact_email} · {v.phone}</span></td>
          <td className={td}>{v.open_submittals}</td>
        </tr>
      ))}
    </Table>
  );
}

export function SubmittalsTable({ r, onOpenDocument }: { r: ProjectRecords; onOpenDocument: (id: string) => void }) {
  return (
    <Table head={["No.", "Title", "Vendor", "Status", "Required by", "Promised", "File"]} empty="No submittals yet">
      {r.submittals.map((s) => (
        <tr key={s.id}>
          <td className={`${td} whitespace-nowrap font-medium`}>{s.number}</td>
          <td className={td}>{s.title}<span className="block text-xs text-muted">{s.spec_section}</span></td>
          <td className={`${td} text-muted`}>{s.vendor}</td>
          <td className={td}>
            <Badge tone={s.status === "approved" ? "ok" : s.days_overdue > 7 ? "err" : s.days_overdue > 0 ? "wait" : "neutral"}>
              {s.days_overdue > 0 ? `${s.days_overdue} d overdue` : s.status.replace(/_/g, " ")}
            </Badge>
          </td>
          <td className={`${td} whitespace-nowrap text-muted`}>{formatDate(s.required_by)}</td>
          <td className={`${td} whitespace-nowrap text-muted`}>{s.committed_date ? formatDate(s.committed_date) : "—"}</td>
          <td className={td}>
            {s.document_id ? <button onClick={() => onOpenDocument(s.document_id!)} className="text-accent hover:underline">View</button>
              : s.status === "not_submitted" ? <span className="text-muted">—</span> : <Badge tone="wait">missing</Badge>}
          </td>
        </tr>
      ))}
    </Table>
  );
}

export function ProcurementTables({ r }: { r: ProjectRecords }) {
  return (
    <div className="space-y-5">
      <div>
        <h3 className="mb-2 text-sm font-semibold">Purchase orders</h3>
        <Table head={["PO", "Description", "Vendor", "Amount", "Status", "Issued"]} empty="No purchase orders yet">
          {r.purchase_orders.map((p) => (
            <tr key={p.id}>
              <td className={`${td} whitespace-nowrap font-medium`}>{p.po_number}</td>
              <td className={td}>{p.description}</td>
              <td className={`${td} text-muted`}>{p.vendor}</td>
              <td className={`${td} whitespace-nowrap`}>{money(p.amount, p.currency)}</td>
              <td className={td}><Badge tone="neutral">{p.status.replace(/_/g, " ")}</Badge></td>
              <td className={`${td} whitespace-nowrap text-muted`}>{formatDate(p.issued_on)}</td>
            </tr>
          ))}
        </Table>
      </div>
      <div>
        <h3 className="mb-2 text-sm font-semibold">Deliveries</h3>
        <Table head={["Item", "PO", "Vendor", "Planned", "Now expected", "Status"]} empty="No deliveries yet">
          {r.deliveries.map((d) => (
            <tr key={d.id}>
              <td className={`${td} font-medium`}>{d.item}{d.notes && <span className="block text-xs font-normal text-muted">{d.notes}</span>}</td>
              <td className={`${td} whitespace-nowrap text-muted`}>{d.po_number}</td>
              <td className={`${td} text-muted`}>{d.vendor}</td>
              <td className={`${td} whitespace-nowrap text-muted`}>{formatDate(d.planned_date)}</td>
              <td className={`${td} whitespace-nowrap`}>{d.actual_date ? formatDate(d.actual_date) : d.revised_date ? formatDate(d.revised_date) : "—"}</td>
              <td className={td}>
                <Badge tone={d.status === "delivered" ? "ok" : d.slip_days > 0 ? (d.slip_days >= 14 ? "err" : "wait") : "neutral"}>
                  {d.status === "delivered" ? "delivered" : d.slip_days > 0 ? `+${d.slip_days} days` : "on track"}
                </Badge>
              </td>
            </tr>
          ))}
        </Table>
      </div>
    </div>
  );
}

export function ScheduleTable({ r }: { r: ProjectRecords }) {
  return (
    <Table head={["Activity", "Name", "Start", "Finish", "After", "Float", "Done"]} empty="No schedule yet">
      {r.schedule.map((a) => (
        <tr key={a.code}>
          <td className={`${td} whitespace-nowrap font-medium`}>{a.code}</td>
          <td className={td}>{a.name} {a.is_critical && <Badge tone="err">critical</Badge>}</td>
          <td className={`${td} whitespace-nowrap text-muted`}>{formatDate(a.start)}</td>
          <td className={`${td} whitespace-nowrap text-muted`}>{formatDate(a.finish)}</td>
          <td className={`${td} text-xs text-muted`}>{a.predecessors.join(", ") || "—"}</td>
          <td className={`${td} text-muted`}>{a.float_days} d</td>
          <td className={`${td} w-28`}>
            <div className="flex items-center gap-2">
              <div className="h-1.5 flex-1 rounded-full bg-line"><div className="h-full rounded-full bg-ok" style={{ width: `${a.percent_complete}%` }} /></div>
              <span className="text-xs text-muted">{a.percent_complete}%</span>
            </div>
          </td>
        </tr>
      ))}
    </Table>
  );
}
