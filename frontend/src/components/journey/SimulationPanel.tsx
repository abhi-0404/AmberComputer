import { CloudOff, FastForward, FlaskConical, MailWarning, Plane, Reply, TrendingUp } from "lucide-react";
import { useState } from "react";
import { api } from "../../api/client";
import { useApi } from "../../lib/useApi";
import { Button } from "../ui/Button";
import { Card } from "../ui/Card";

/** Demo-only controls for the SIMULATED outside world. Nothing here pretends to be
 *  real: every action is labelled, logged, and only happens when you click. */
export function SimulationPanel({ jobId, onChanged }: { jobId?: string; onChanged: () => void }) {
  const { data, reload } = useApi(() => api.simulation(), []);
  const [busy, setBusy] = useState(false);
  const [log, setLog] = useState<string[]>([]);

  const run = async (fn: () => Promise<{ happened?: string[] } | unknown>, label?: string) => {
    setBusy(true);
    try {
      const r = (await fn()) as { happened?: string[] };
      setLog(r?.happened ?? (label ? [label] : []));
    } catch (e) {
      setLog([e instanceof Error ? e.message : "Failed"]);
    } finally {
      setBusy(false);
      reload();
      onChanged();
    }
  };

  const waiting = (data?.waiting ?? []).filter((w) => !jobId || w.job_id === jobId);

  return (
    <Card className="border-dashed border-ai/40 p-5">
      <div className="flex items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-ai"><FlaskConical size={16} /> Demo controls</h2>
        <span className="rounded-full bg-ai/10 px-2 py-0.5 text-xs text-ai">Simulated day {data?.day ?? "–"}</span>
      </div>
      <p className="mt-1 text-xs text-muted">
        Simulates the outside world so you can see a multi-day job in minutes. Nothing here is a real vendor or email.
      </p>

      <div className="mt-4 flex flex-wrap gap-2">
        <Button variant="secondary" disabled={busy} onClick={() => run(() => api.advanceTime(1))}><FastForward size={15} /> 1 day passes</Button>
        <Button variant="secondary" disabled={busy} onClick={() => run(() => api.advanceTime(3))}><FastForward size={15} /> 3 days pass</Button>
        <Button variant="secondary" disabled={busy} title="Proves retries are safe: emails already sent are not sent again"
                onClick={() => run(() => api.injectFault("send_email", 1), "The 2nd email send will fail once. Watch Amber retry without re-sending the 1st.")}>
          <MailWarning size={15} /> Make 2nd email fail once
        </Button>
      </div>

      <p className="mt-4 text-xs font-semibold">Surprises from the world</p>
      <div className="mt-2 flex flex-wrap gap-2">
        <Button variant="secondary" disabled={busy} title="A vendor raises a quoted price by 4%. An approved PO at the old price will NOT be placed."
                onClick={() => run(() => api.worldEvent("price_change", { percent: 4 }))}>
          <TrendingUp size={15} /> Vendor raises price 4%
        </Button>
        <Button variant="secondary" disabled={busy} title="The project manager is away; approvals go to the delegate"
                onClick={() => run(() => api.worldEvent("approver_leave", { days: 3 }))}>
          <Plane size={15} /> PM on leave 3 days
        </Button>
        <Button variant="secondary" disabled={busy} title="The mailbox fails once; Amber retries safely"
                onClick={() => run(() => api.worldEvent("tool_outage", { tool: "send_email" }))}>
          <CloudOff size={15} /> Mailbox outage
        </Button>
      </div>
      <p className="mt-2 text-xs text-muted">
        Time also passes by itself (Settings → Simulation). A chaos seed there makes these surprises happen on their own, the same way every time.
      </p>

      {waiting.length > 0 && (
        <div className="mt-4">
          <p className="text-xs font-semibold">Waiting for replies</p>
          <ul className="mt-2 space-y-2">
            {waiting.map((w) => (
              <li key={w.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-surface px-3 py-2 text-xs">
                <span className="text-muted">
                  <span className="text-ink">{w.vendor ?? w.waiting_for}</span> · {w.waiting_days} day(s)
                  {!w.reply_expected && " · this vendor tends not to reply"}
                </span>
                <button disabled={busy} onClick={() => run(() => api.replyNow(w.id))}
                        className="inline-flex items-center gap-1 text-accent hover:underline disabled:opacity-50">
                  <Reply size={13} /> Reply now
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}

      {Object.keys(data?.injected_faults ?? {}).length > 0 && (
        <p className="mt-3 text-xs text-wait">Armed failure: {Object.keys(data!.injected_faults).join(", ")}</p>
      )}
      {log.length > 0 && (
        <ul className="mt-4 space-y-1 rounded-lg bg-surface p-3 text-xs text-muted" aria-live="polite">
          {log.map((l, i) => <li key={i}>• {l}</li>)}
        </ul>
      )}
    </Card>
  );
}
