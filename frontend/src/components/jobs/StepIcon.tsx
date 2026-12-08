import { Ban, CheckCircle2, Circle, Clock, Hourglass, Loader2, MessageCircleQuestion, XCircle } from "lucide-react";

/** Visual markers from the spec: green check = done, amber = working,
 *  yellow = waiting, grey = upcoming, red = failed. Shapes differ too,
 *  so status is clear even without colour. */
export function StepIcon({ status, size = 20 }: { status: string; size?: number }) {
  switch (status) {
    case "completed":
      return <CheckCircle2 size={size} className="text-ok" aria-label="Completed" />;
    case "in_progress":
    case "planning":
      return <Loader2 size={size} className="animate-spin text-accent" aria-label="In progress" />;
    case "waiting_approval":
      return <Hourglass size={size} className="text-wait" aria-label="Waiting for approval" />;
    case "waiting_response":
      return <Clock size={size} className="text-wait" aria-label="Waiting for response" />;
    case "waiting_input":
      return <MessageCircleQuestion size={size} className="text-wait" aria-label="Waiting for your answer" />;
    case "failed":
      return <XCircle size={size} className="text-err" aria-label="Failed" />;
    case "blocked":
      return <Ban size={size} className="text-err" aria-label="Blocked" />;
    default:
      return <Circle size={size} className="text-line" aria-label="Upcoming" />;
  }
}
