# Amber Computer: 5-minute demo script

**For:** whoever records the Round 1 demo video. Every click below exists in the app today. Times are targets.

## Before you record (once)
1. From the project folder: `.\setup.cmd`, then `.\reset-demo.cmd` (a clean Project Alpha).
2. `backend\.env`: set `LLM_PROVIDER=gemini` and your `GEMINI_API_KEY` (the "unfamiliar job" needs a model; everything else also works without one).
3. Start `.\start-backend.cmd` and `.\start-frontend.cmd`, open http://localhost:5173.
4. Settings → **Simulation (demo)** → seconds per day **0** (time moves only when you press the button, so nothing happens while you talk). Chaos seed: empty.
5. Settings → **Job execution** → pause between steps **1 s** (the plan visibly fills in).
6. Have a second terminal ready for the restart.

## The script

### 0:00–0:30 · The problem
> "A project engineer's week is follow-through: chasing vendors, reading vague replies, noticing a slipped date, updating the schedule, and never sending the same email twice. Amber is an AI project engineer that does that, over days, and that another agent can call over MCP."

Show the **Overview** page: Project Alpha, overdue submittals, delayed deliveries.

### 0:30–1:30 · A job in plain English → a plan → approval
1. **New Job** → first example (*"Find all submittals that are more than seven days overdue…"*) → **Start Job**.
2. Point at the plan forming step by step, the specialist named on each step, and **"Why Amber is N% sure"** on a finished step.
3. It stops at **Waiting for approval**. Open **Approvals**: each email shows exactly what will be sent, to whom, and why.
4. Approve one: the **"This cannot be undone"** check appears. Tick it → **Confirm & approve**. Approve the rest.
> "Nothing leaves the system without a person saying yes, and the backend enforces that, not just the button."

### 1:30–2:30 · Days pass, replies arrive in plain text
1. **Job Journey** (this job) → **Demo controls** → **3 days pass**.
2. Point at the replies: plain text that Amber reads itself. A **firm** date becomes a proposed record update; a **vague** one (*"around the 27th, subject to the mill"*) is shown as a range and handed to you, not applied.
3. **3 days pass** again: the silent vendor times out, so the job flags it instead of waiting forever.
4. **Approvals** → approve the record update → the job adds a schedule re-check by itself and completes.

### 2:30–3:15 · Restart, no duplicate
1. While a job is **waiting for replies**, stop the backend (Ctrl+C in its terminal), then start it again.
2. Job Journey: *"Amber restarted and is continuing from your last saved progress."*
3. **Make 2nd email fail once** on another follow-up job → the Activity Log shows the retry and *"Skipped 'send_email' – this action was already completed earlier"*.
> "We tested this the hard way: 50 seeded worlds, each crashed right after a random email or purchase order. Zero duplicate actions, zero stuck jobs."

### 3:15–4:15 · A job it was never built for, and a report you can check
1. **New Job** → *"Which delayed deliveries have slipped by more than 10 days?"* → Start.
2. The plan shows the **Analyst Agent**: the model picks tools; every call is logged; the answer cites only records a tool really returned.
3. Open a finished switchgear review (Overview → *Run the 3 demo jobs*, or start the second example): the **Final Report** cites **`Spec_26-23-00_LV_Switchgear.pdf, p.1: "Main busbar 4000 A minimum"`**, the page and the exact words, re-checked against the PDF.

### 4:15–5:00 · Proof, not claims
Show `docs/ACCEPTANCE.md` (Kaya's requirements → the test that proves each) and the AmberBench table from the README:
> "AmberBench grades 14 jobs by the final database state, three tries each. We report pass^1 and pass^3, made-up citations, cost and time per job, and a failure label for every miss. Everything reruns with one command, offline or with your own model."

## If something goes wrong on camera
- A question appears (**Questions from Amber**): that is the trust layer working. Answer *Continue* and say so.
- The model is rate-limited (HTTP 429): Amber retries, then falls back to its rules and says so on the job.
