import { Bell, Bot, Check, Clock, Database, FolderKanban, Gauge, KeyRound, Plug, ShieldAlert, User, X, type LucideIcon } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { api } from "../api/client";
import type { AppSettings } from "../api/types";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { ErrorState, LoadingState } from "../components/ui/States";
import { useAttention } from "../context/AttentionContext";
import { useProject } from "../context/ProjectContext";
import { useApi } from "../lib/useApi";

const field = "mt-1 block w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink focus:border-accent focus:outline-none";

function Section({ icon: Icon, title, subtitle, children }: { icon: LucideIcon; title: string; subtitle: string; children: ReactNode }) {
  return (
    <Card className="p-5 sm:p-6">
      <div className="mb-4 flex items-start gap-3">
        <span className="grid h-9 w-9 shrink-0 place-items-center rounded-lg bg-surface text-accent"><Icon size={17} /></span>
        <div><h2 className="font-semibold">{title}</h2><p className="text-xs text-muted">{subtitle}</p></div>
      </div>
      {children}
    </Card>
  );
}

/** Save button + inline result for one section. */
function useSaver(onSaved: (s: AppSettings) => void) {
  const [state, setState] = useState<{ busy: boolean; msg: string | null; ok: boolean }>({ busy: false, msg: null, ok: true });
  const save = async (section: string, values: Record<string, unknown>) => {
    setState({ busy: true, msg: null, ok: true });
    try {
      onSaved(await api.saveSettings(section, values));
      setState({ busy: false, msg: "Saved", ok: true });
    } catch (e) {
      setState({ busy: false, msg: e instanceof Error ? e.message : "Could not save", ok: false });
    }
  };
  const status = state.msg && <span className={`text-xs ${state.ok ? "text-ok" : "text-err"}`}>{state.msg}</span>;
  return { save, busy: state.busy, status };
}

function Toggle({ label, hint, checked, onChange }: { label: string; hint?: string; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <label className="flex cursor-pointer items-start justify-between gap-4 py-2">
      <span><span className="text-sm">{label}</span>{hint && <span className="block text-xs text-muted">{hint}</span>}</span>
      <input type="checkbox" role="switch" checked={checked} onChange={(e) => onChange(e.target.checked)}
             className="peer sr-only" />
      <span aria-hidden className={`relative mt-0.5 h-5 w-9 shrink-0 rounded-full transition-colors peer-focus-visible:outline peer-focus-visible:outline-2 peer-focus-visible:outline-accent ${checked ? "bg-accent" : "bg-line"}`}>
        <span className={`absolute top-0.5 h-4 w-4 rounded-full bg-white transition-all ${checked ? "left-[18px]" : "left-0.5"}`} />
      </span>
    </label>
  );
}

export default function SettingsPage() {
  const { data, error, loading, reload } = useApi(() => api.settings(), []);
  const [s, setS] = useState<AppSettings | null>(null);
  useEffect(() => { if (data) setS(data); }, [data]);

  if (loading && !s) return <LoadingState />;
  if (error && !s) return <ErrorState message={error} onRetry={reload} />;
  if (!s) return null;
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold sm:text-2xl">Settings</h1>
        <p className="mt-1 text-sm text-muted">Changes are checked by the server before they are saved. API keys are never shown here.</p>
      </div>
      <div className="grid gap-6 xl:grid-cols-2">
        <ProfileSection s={s} onSaved={setS} />
        <AISection s={s} onSaved={setS} />
        <ExecutionSection s={s} onSaved={setS} />
        {s.data.demo_mode && <SimulationSection s={s} onSaved={setS} />}
        <NotificationsSection s={s} onSaved={setS} />
        <ProjectsSection s={s} onSaved={setS} />
        <IntegrationsSection s={s} />
        <DataSection s={s} onReset={reload} />
      </div>
    </div>
  );
}

type Props = { s: AppSettings; onSaved: (s: AppSettings) => void };

function ProfileSection({ s, onSaved }: Props) {
  const [v, setV] = useState(s.profile ?? { name: "", email: "", role: "" });
  const [state, setState] = useState<string | null>(null);
  const [ok, setOk] = useState(true);
  const save = async () => {
    try {
      onSaved(await api.saveSettings("profile", v)); setOk(true); setState("Saved");
    } catch (e) { setOk(false); setState(e instanceof Error ? e.message : "Could not save"); }
  };
  return (
    <Section icon={User} title="User profile" subtitle="Shown on approvals and in the audit log">
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="text-xs text-muted">Name<input value={v.name} onChange={(e) => setV({ ...v, name: e.target.value })} className={field} /></label>
        <label className="text-xs text-muted">Role<input value={v.role} onChange={(e) => setV({ ...v, role: e.target.value })} className={field} /></label>
        <label className="text-xs text-muted sm:col-span-2">Email<input type="email" value={v.email} onChange={(e) => setV({ ...v, email: e.target.value })} className={field} /></label>
      </div>
      <div className="mt-4 flex items-center justify-end gap-3">{state && <span className={`text-xs ${ok ? "text-ok" : "text-err"}`}>{state}</span>}<Button onClick={save}>Save profile</Button></div>
    </Section>
  );
}

function AISection({ s, onSaved }: Props) {
  const [v, setV] = useState(s.ai);
  const { save, busy, status } = useSaver(onSaved);
  const [test, setTest] = useState<{ ok: boolean; message: string } | null>(null);
  const chosen = s.ai_status.providers.find((p) => p.id === v.provider);
  return (
    <Section icon={Bot} title="AI model" subtitle="Which AI Amber uses to plan jobs and summarise documents">
      <div className={`mb-4 rounded-lg p-3 text-xs ${s.ai_status.using_ai ? "bg-ok/10 text-ok" : "bg-ai/10 text-ai"}`}>
        Currently using: <strong>{s.ai_status.using_ai ? s.ai_status.active : "rule-based demo logic (no AI calls)"}</strong>
        {s.ai_status.note && <span className="mt-1 block text-wait">{s.ai_status.note}</span>}
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="text-xs text-muted">Provider
          <select value={v.provider} onChange={(e) => {
            const p = s.ai_status.providers.find((x) => x.id === e.target.value);
            setV({ ...v, provider: e.target.value, model: p?.default_model ?? "" });
          }} className={field}>
            {s.ai_status.providers.map((p) => <option key={p.id} value={p.id}>{p.label}{p.id !== "demo" && !p.key_configured ? " (no key)" : ""}</option>)}
          </select>
        </label>
        <label className="text-xs text-muted">Model
          <input value={v.model} disabled={v.provider === "demo"} onChange={(e) => setV({ ...v, model: e.target.value })} className={`${field} disabled:opacity-50`} />
        </label>
      </div>
      {chosen && chosen.id !== "demo" && (
        <p className={`mt-2 flex items-center gap-1.5 text-xs ${chosen.key_configured ? "text-ok" : "text-wait"}`}>
          <KeyRound size={13} /> {chosen.key_configured ? "API key found on the server."
            : `No key yet: add ${chosen.id.toUpperCase()}_API_KEY to backend/.env and restart the backend. Until then Amber uses its rules.`}
        </p>
      )}
      <div className="mt-3 divide-y divide-line">
        <Toggle label="Use AI to plan jobs" hint="The AI chooses from Amber's skill list; its answer is validated." checked={v.use_for_planning} onChange={(x) => setV({ ...v, use_for_planning: x })} />
        <Toggle label="Use AI to summarise documents" hint="Summaries must cite real documents; invented citations are dropped." checked={v.use_for_summaries} onChange={(x) => setV({ ...v, use_for_summaries: x })} />
      </div>
      <div className="mt-4 flex flex-wrap items-center justify-end gap-3">
        {test && <span className={`flex items-center gap-1 text-xs ${test.ok ? "text-ok" : "text-err"}`}>{test.ok ? <Check size={13} /> : <X size={13} />}{test.message}</span>}
        {status}
        <Button variant="secondary" onClick={async () => setTest(await api.testAI().catch((e) => ({ ok: false, message: String(e.message) })))}>Test connection</Button>
        <Button disabled={busy} onClick={() => save("ai", v)}>Save AI settings</Button>
      </div>
    </Section>
  );
}

function ExecutionSection({ s, onSaved }: Props) {
  const [v, setV] = useState(s.execution);
  const { save, busy, status } = useSaver(onSaved);
  const num = (k: keyof typeof v) => (e: { target: { value: string } }) => setV({ ...v, [k]: Number(e.target.value) });
  return (
    <Section icon={Gauge} title="Job execution" subtitle="How Amber paces and retries work">
      <div className="grid gap-3 sm:grid-cols-3">
        <label className="text-xs text-muted">Pause between steps (s)<input type="number" min={0} max={10} step={0.5} value={v.step_delay_seconds} onChange={num("step_delay_seconds")} className={field} /></label>
        <label className="text-xs text-muted">Attempts per step<input type="number" min={1} max={5} value={v.max_step_attempts} onChange={num("max_step_attempts")} className={field} /></label>
        <label className="text-xs text-muted">Stop waiting for replies after (days)<input type="number" min={1} max={30} value={v.reply_timeout_days} onChange={num("reply_timeout_days")} className={field} /></label>
        <label className="text-xs text-muted">Ask me when Amber is less sure than (0-1)<input type="number" min={0} max={1} step={0.05} value={v.confidence_threshold} onChange={num("confidence_threshold")} className={field} /></label>
      </div>
      <p className="mt-2 text-xs text-muted">The pause only makes progress easier to follow; the work itself is real. Retries never repeat a completed external action.</p>
      <div className="mt-4 flex items-center justify-end gap-3">{status}<Button disabled={busy} onClick={() => save("execution", v)}>Save</Button></div>
    </Section>
  );
}

function SimulationSection({ s, onSaved }: Props) {
  const [v, setV] = useState(s.simulation);
  const { save, busy, status } = useSaver(onSaved);
  return (
    <Section icon={Clock} title="Simulation (demo)" subtitle="How the simulated world moves on its own">
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="text-xs text-muted">Real seconds per simulated day (0 = only the buttons move time)
          <input type="number" min={0} step={30} value={v.seconds_per_day}
                 onChange={(e) => setV({ ...v, seconds_per_day: Number(e.target.value) })} className={field} />
        </label>
        <label className="text-xs text-muted">Chaos seed (empty = no surprises)
          <input type="number" min={0} value={v.chaos_seed ?? ""}
                 onChange={(e) => setV({ ...v, chaos_seed: e.target.value === "" ? null : Number(e.target.value) })} className={field} />
        </label>
      </div>
      <p className="mt-2 text-xs text-muted">
        With a seed, vendors reply partly, contradict themselves or go quiet, prices change and tools fail, and the same seed always gives the same surprises.
      </p>
      <div className="mt-4 flex items-center justify-end gap-3">{status}<Button disabled={busy} onClick={() => save("simulation", v)}>Save</Button></div>
    </Section>
  );
}

function NotificationsSection({ s, onSaved }: Props) {
  const [v, setV] = useState(s.notifications);
  const { save, busy, status } = useSaver(onSaved);
  const { refresh } = useAttention();
  return (
    <Section icon={Bell} title="Notifications" subtitle="What appears under the bell">
      <div className="divide-y divide-line">
        <Toggle label="Approvals needed" checked={v.approvals} onChange={(x) => setV({ ...v, approvals: x })} />
        <Toggle label="Jobs completed" checked={v.completed} onChange={(x) => setV({ ...v, completed: x })} />
        <Toggle label="Vendor replies" checked={v.vendor_replies} onChange={(x) => setV({ ...v, vendor_replies: x })} />
        <Toggle label="Failures that need attention" checked={v.failures} onChange={(x) => setV({ ...v, failures: x })} />
      </div>
      <div className="mt-4 flex items-center justify-end gap-3">{status}<Button disabled={busy} onClick={async () => { await save("notifications", v); refresh(); }}>Save</Button></div>
    </Section>
  );
}

function ProjectsSection({ s, onSaved }: Props) {
  const { projects } = useProject();
  const [v, setV] = useState(s.projects);
  const { save, busy, status } = useSaver(onSaved);
  return (
    <Section icon={FolderKanban} title="Project preferences" subtitle="Defaults Amber uses when your instruction doesn't say">
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="text-xs text-muted">Default project
          <select value={v.default_project_id ?? ""} onChange={(e) => setV({ ...v, default_project_id: e.target.value || null })} className={field}>
            <option value="">— none —</option>
            {projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
          </select>
        </label>
        <label className="text-xs text-muted">"Overdue" means more than (days)
          <input type="number" min={0} max={90} value={v.default_overdue_days} onChange={(e) => setV({ ...v, default_overdue_days: Number(e.target.value) })} className={field} />
        </label>
      </div>
      <div className="mt-4 flex items-center justify-end gap-3">{status}<Button disabled={busy} onClick={() => save("projects", v)}>Save</Button></div>
    </Section>
  );
}

function IntegrationsSection({ s }: { s: AppSettings }) {
  return (
    <Section icon={Plug} title="Tool integrations" subtitle="The tools Amber can use. Simulated ones never touch a real system.">
      <ul className="divide-y divide-line">
        {s.integrations.map((t) => (
          <li key={t.name} className="flex items-start justify-between gap-3 py-2">
            <div className="min-w-0"><p className="font-mono text-xs text-ink">{t.name}</p><p className="text-xs text-muted">{t.description}</p></div>
            <div className="flex shrink-0 flex-wrap justify-end gap-1">
              {t.external && <Badge tone="wait">needs approval</Badge>}
              <Badge tone={t.simulated ? "ai" : "ok"}>{t.simulated ? "simulated" : "connected"}</Badge>
            </div>
          </li>
        ))}
      </ul>
    </Section>
  );
}

function DataSection({ s, onReset }: { s: AppSettings; onReset: () => void }) {
  const { reloadProjects } = useProject();
  const [typing, setTyping] = useState("");
  const [open, setOpen] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const reset = async () => {
    try {
      const r = await api.resetDemo();
      setMsg({ ok: true, text: r.message }); setOpen(false); setTyping("");
      await reloadProjects(); onReset();
    } catch (e) { setMsg({ ok: false, text: e instanceof Error ? e.message : "Reset failed" }); }
  };
  const d = s.data;
  return (
    <Section icon={Database} title="Data & security" subtitle="Where your data lives and how secrets are handled">
      <dl className="grid grid-cols-2 gap-3 text-xs sm:grid-cols-4">
        {([["Storage", d.database], ["Size", `${d.database_size_kb} KB`], ["Documents", d.documents], ["Audit entries", d.audit_entries]] as const).map(([k, val]) => (
          <div key={k} className="rounded-lg bg-surface p-2"><dt className="text-muted">{k}</dt><dd className="mt-0.5 text-ink">{val}</dd></div>
        ))}
      </dl>
      <p className="mt-3 flex items-start gap-2 text-xs text-muted"><KeyRound size={14} className="mt-0.5 shrink-0 text-ok" />{d.secrets}</p>
      <p className="mt-1 text-xs text-muted">Export the full audit trail from the Activity Log (Export CSV).</p>
      {d.demo_mode && (
        <div className="mt-4 rounded-lg border border-err/30 p-4">
          <p className="flex items-center gap-2 text-sm font-medium"><ShieldAlert size={16} className="text-err" /> Reset demo data</p>
          <p className="mt-1 text-xs text-muted">Deletes every job, approval, log entry and uploaded file, then reloads Project Alpha. This cannot be undone.</p>
          {!open ? <Button variant="secondary" className="mt-3" onClick={() => setOpen(true)}>Reset demo data…</Button> : (
            <div className="mt-3 space-y-2">
              <label className="text-xs text-muted">Type <strong className="text-ink">RESET</strong> to confirm
                <input value={typing} onChange={(e) => setTyping(e.target.value)} className={field} autoComplete="off" />
              </label>
              <div className="flex gap-2">
                <Button variant="ghost" onClick={() => { setOpen(false); setTyping(""); }}>Cancel</Button>
                <Button disabled={typing !== "RESET"} onClick={reset} className="!bg-err !text-white">Delete everything & reload demo</Button>
              </div>
            </div>
          )}
          {msg && <p className={`mt-2 text-xs ${msg.ok ? "text-ok" : "text-err"}`}>{msg.text}</p>}
        </div>
      )}
    </Section>
  );
}
