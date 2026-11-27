import { Bot, ListChecks, ShieldCheck, Sparkles } from "lucide-react";
import { JobComposer } from "../components/jobs/JobComposer";
import { Card } from "../components/ui/Card";

const HOW = [
  { icon: Sparkles, title: "Understands", text: "Reads your instruction and works out what you need." },
  { icon: ListChecks, title: "Plans", text: "Breaks the job into clear steps you can follow." },
  { icon: Bot, title: "Works", text: "Hands each step to the right specialist and checks the results." },
  { icon: ShieldCheck, title: "Asks first", text: "Waits for your approval before anything leaves the system." },
];

export default function NewJobPage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold sm:text-2xl">Give Amber a job</h1>
        <p className="mt-1 text-sm text-muted">Describe the work in plain English, the way you would brief a project engineer.</p>
      </div>
      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="p-5 sm:p-6 lg:col-span-2">
          <JobComposer />
        </Card>
        <Card className="p-5 sm:p-6">
          <h2 className="text-sm font-semibold">What happens next</h2>
          <ol className="mt-4 space-y-4">
            {HOW.map(({ icon: Icon, title, text }, i) => (
              <li key={title} className="flex gap-3">
                <span className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-ai/10 text-ai"><Icon size={16} /></span>
                <div>
                  <p className="text-sm font-medium">{i + 1}. {title}</p>
                  <p className="text-xs text-muted">{text}</p>
                </div>
              </li>
            ))}
          </ol>
        </Card>
      </div>
    </div>
  );
}
