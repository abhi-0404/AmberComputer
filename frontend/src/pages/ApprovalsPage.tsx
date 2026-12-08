import { ShieldCheck } from "lucide-react";
import { useState } from "react";
import { api } from "../api/client";
import { ApprovalCard } from "../components/approvals/ApprovalCard";
import { QuestionCard } from "../components/questions/QuestionCard";
import { Card } from "../components/ui/Card";
import { EmptyState, ErrorState, LoadingState } from "../components/ui/States";
import { useApi } from "../lib/useApi";

const TABS = [
  { key: "pending", label: "Pending" },
  { key: "approved", label: "Approved" },
  { key: "rejected", label: "Rejected" },
  { key: "all", label: "History" },
];

export default function ApprovalsPage() {
  const [tab, setTab] = useState("pending");
  const { data, error, loading, reload } = useApi(() => api.approvals(tab), [tab]);
  const { data: questions, reload: reloadQuestions } = useApi(() => api.questions("pending"), []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold sm:text-2xl">Approvals</h1>
        <p className="mt-1 max-w-3xl text-sm text-muted">
          Amber never sends an email or changes a project record on its own. Review exactly what it wants to do,
          then approve or reject. Your decision is checked again on the server before anything happens.
        </p>
      </div>

      {questions && questions.length > 0 && (
        <section className="space-y-3" aria-label="Questions from Amber">
          <h2 className="text-sm font-semibold">Questions from Amber ({questions.length})</h2>
          <p className="text-xs text-muted">Amber was not sure enough to continue these jobs, so it stopped and asked.</p>
          {questions.map((q) => <QuestionCard key={q.id} q={q} onAnswered={() => { reloadQuestions(); reload(); }} />)}
        </section>
      )}

      <div className="-mx-4 overflow-x-auto px-4 sm:mx-0 sm:px-0" role="tablist">
        <div className="flex w-max gap-2">
          {TABS.map((t) => (
            <button key={t.key} role="tab" aria-selected={tab === t.key} onClick={() => setTab(t.key)}
                    className={`rounded-full border px-3 py-1.5 text-xs font-medium ${
                      tab === t.key ? "border-accent bg-accent/10 text-accent" : "border-line text-muted hover:text-ink"}`}>
              {t.label}
              {t.key === "pending" && tab === "pending" && data ? ` (${data.length})` : ""}
            </button>
          ))}
        </div>
      </div>

      {error && <ErrorState message={error} onRetry={reload} />}
      {loading && !data ? <LoadingState /> : data && data.length ? (
        <div className="grid gap-4 xl:grid-cols-2">
          {data.map((a) => <ApprovalCard key={a.id} a={a} onDecided={reload} />)}
        </div>
      ) : (
        <Card>
          <EmptyState icon={ShieldCheck} title={tab === "pending" ? "Nothing needs your approval" : "Nothing here yet"}>
            {tab === "pending" ? "When Amber prepares an action that affects the outside world, it will appear here." : ""}
          </EmptyState>
        </Card>
      )}
    </div>
  );
}
