import { MessageCircleQuestion, Play, Square } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../api/client";
import type { Clarification } from "../../api/types";
import { timeAgo } from "../../lib/format";
import { Button } from "../ui/Button";
import { Card } from "../ui/Card";

/** Phase 5: Amber was not sure enough to go on, so it asks. The answer lets the job continue from where it
 *  stopped (the work already done is kept), or stops it. */
export function QuestionCard({ q, onAnswered, showJob = true }: {
  q: Clarification; onAnswered: () => void; showJob?: boolean;
}) {
  const [answer, setAnswer] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function send(proceed: boolean) {
    setBusy(true);
    setError(null);
    try {
      await api.answerQuestion(q.id, { answer: answer.trim() || (proceed ? "Continue." : "Stop."), proceed });
      onAnswered();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not save your answer");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card className="border-wait/40">
      <div className="flex items-start gap-3">
        <MessageCircleQuestion size={20} className="mt-0.5 shrink-0 text-wait" aria-hidden />
        <div className="min-w-0 flex-1 space-y-3">
          <div>
            <p className="text-xs text-muted">
              {showJob && q.job_title && <><Link to={`/jobs/${q.job_id}`} className="underline">{q.job_title}</Link> · </>}
              {q.step_title} · asked {q.created_at ? timeAgo(q.created_at) : ""}
            </p>
            <p className="mt-1 text-sm font-medium">{q.question}</p>
          </div>

          <div className="rounded-lg border border-line bg-surface p-3">
            <p className="text-xs font-semibold">
              Amber is {Math.round(q.confidence * 100)}% sure (it asks below {Math.round(q.threshold * 100)}%). Why:
            </p>
            <ul className="mt-1 space-y-0.5 text-xs text-muted">
              {q.reasons.map((r, i) => (
                <li key={i}><span className="text-ink">×{r.effect.toFixed(2)}</span> {r.detail}</li>
              ))}
            </ul>
          </div>

          {q.status === "pending" ? (
            <div>
              <label className="text-sm font-medium" htmlFor={`q-${q.id}`}>Your answer</label>
              <textarea id={`q-${q.id}`} value={answer} onChange={(e) => setAnswer(e.target.value)} rows={2} maxLength={2000}
                        placeholder="e.g. The specification is right: 415 V. Continue."
                        className="mt-1 w-full rounded-lg border border-line bg-bg p-2 text-sm focus:border-accent focus:outline-none" />
              <p className="mt-1 text-xs text-muted">Your answer is saved as an assumption and appears in the final report.</p>
              <div className="mt-3 flex flex-col gap-2 sm:flex-row sm:justify-end">
                <Button variant="secondary" onClick={() => send(false)} disabled={busy}><Square size={14} /> Stop the job</Button>
                <Button onClick={() => send(true)} disabled={busy}><Play size={14} /> {busy ? "Saving…" : "Continue"}</Button>
              </div>
              {error && <p className="mt-2 text-sm text-err">{error}</p>}
            </div>
          ) : (
            <p className="border-t border-line pt-2 text-xs text-muted">
              Answered: “{q.answer}” · {q.proceed ? "Amber continued" : "the job was paused"}
            </p>
          )}
        </div>
      </div>
    </Card>
  );
}
