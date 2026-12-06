# Amber Computer — Learning Log

A running record of what we built, what you learned, the problems we hit and how we fixed them.

---

## Phase 1 — Foundation (2026-11-27)

### What we built
- **Backend** (Python + FastAPI): a web API with a SQLite database holding 21 tables, and PROJECT ALPHA demo data loaded automatically on first start.
- **Frontend** (React + Vite + TypeScript + Tailwind): the app shell (sidebar, top bar, mobile menu), the design system (colours, buttons, badges, cards) and a working **Overview Dashboard** that reads real data from the API.

### Key concepts
| Concept | One-line explanation | Where to see it |
|---|---|---|
| REST API | The frontend asks the backend for data over HTTP, e.g. `GET /api/projects`. | `backend/app/api/routes/` |
| ORM (SQLAlchemy) | Python classes describe database tables; you work with objects, not raw SQL. | `backend/app/models/` |
| Foreign key | A column that points at a row in another table (a submittal → its vendor). | `vendor_id` in `models/project.py` |
| Schema vs model | *Model* = how data is stored. *Schema* = what JSON leaves the server. | `schemas/project.py` |
| Dependency injection | FastAPI hands each request a DB session via `Depends(get_db)`. | `routes/projects.py` |
| Lifespan | Code that runs once when the server starts (create tables, seed data). | `app/main.py` |
| Environment variables | Settings/secrets live in `.env`, never in code or the frontend. | `config.py`, `.env.example` |
| React component | A function that returns UI; small reusable pieces build pages. | `frontend/src/components/` |
| React Context | Share state (selected project) with every page without passing props. | `context/ProjectContext.tsx` |
| Custom hook | Reusable logic, e.g. `useApi` handles loading/error/data for any API call. | `lib/useApi.ts` |
| Dev proxy | Vite forwards `/api/*` to port 8000, so the browser talks to one address. | `vite.config.ts` |
| Design tokens | Colours defined once (`--color-accent`) and reused as `bg-accent`, `text-accent`. | `src/index.css` |
| Responsive design | `lg:` / `sm:` prefixes change layout by screen width (sidebar → drawer). | `Sidebar.tsx` |

### Problems & solutions
1. **`ImportError: DLL load failed … An Application Control policy has blocked this file`**
   - *Meaning:* Windows **Smart App Control** stopped a compiled SQLAlchemy file (`_cache_key_cy.pyd`) the first time it was loaded.
   - *Fix:* Running the import again worked — Windows checked the file's reputation and allowed it. If it ever keeps failing, reinstall: `pip install --force-reinstall sqlalchemy`, or check *Windows Security → App & browser control → Smart App Control*.
2. **`sqlite3.IntegrityError: FOREIGN KEY constraint failed`** while seeding
   - *Meaning:* We inserted a schedule activity that pointed at a delivery record that didn't exist yet.
   - *Cause:* SQLAlchemy orders inserts using declared `relationship()`s; `ScheduleActivity → DeliveryRecord` only had a foreign-key column, so the order was wrong.
   - *Fix:* `db.flush()` after each group of records forces them into the database in the order we wrote them.
   - *Why it was safe:* the seed is one transaction, so the failure rolled everything back — no half-written data.
3. **Times shown in the wrong timezone** (potential bug, caught early)
   - SQLite drops the "Z" (UTC) marker from stored times. `parseUtc()` in `lib/format.ts` adds it back.
4. **Mobile top bar overlap** — the "Demo data" badge covered the project selector at 375px. Hidden on small screens (`hidden sm:inline`) since the welcome card already shows it.

### How to test Phase 1
- `http://localhost:8000/docs` → interactive API docs. Try `GET /api/dashboard` with `project_id=prj_alpha`.
- `http://localhost:5173` → dashboard shows **9 project risks** calculated from demo records.
- Stop and restart the backend: the data is still there (it's in `backend/data/amber.db`) and is **not** seeded twice.

### What to learn next
- How a background worker runs long tasks without blocking the API.
- State machines: how a job moves between `planning → in_progress → waiting_approval → completed`.
- Server-Sent Events (SSE): how the server pushes live updates to the browser.

---

## Phase 2 — The job engine (2026-11-27)

### What we built
- **Planner** (`agents/planner.py`): turns plain English into a plan by choosing skills from a **capability library** (`agents/skills.py`) and adding the skills they depend on.
- **14 skills, 5 specialists** (`agents/specialists/`): each specialist returns the same structured result (findings, evidence, assumptions, missing info, confidence, recommendations, conflicts).
- **Tools** (`tools/`): small functions over real project data, all called through `ToolRunner`, which logs every call and blocks repeated external actions.
- **Verifier** (`agents/verifier.py`): checks that evidence exists and recomputes key numbers straight from the database.
- **Engine + background worker** (`agents/engine.py`, `workers/job_worker.py`): runs jobs off the web request, saves after every step, pauses for approval, retries failures, and recovers jobs after a restart.
- **Live updates** (SSE at `/api/jobs/{id}/stream`) and 4 screens: New Job, My Jobs, Job Workspace, AI Specialists.

### Key concepts
| Concept | One-line explanation | Where to see it |
|---|---|---|
| Composition over fixed workflows | Plans are built from reusable skills, so new instructions produce new plans. | `skills.py`, `planner.py` |
| Dependency closure | If a skill needs another skill's output, the planner adds it automatically. | `requires` in `skills.py` |
| Structured agent output | Every specialist returns the same `SpecialistResult` shape, so Amber can check any of them. | `agents/types.py` |
| Verification | Don't trust, check: recount from the database and confirm evidence exists. | `verifier.py` |
| Background worker / queue | Slow work runs in a separate thread; the API answers immediately. | `job_worker.py` |
| Checkpointing | Each step's result is saved on its row, so a restart continues at the first unfinished step. | `run_job()` in `engine.py` |
| Idempotency key | A unique ID per external action; if it already succeeded, it's never done again. | `ToolRunner.run()` |
| Re-entrant steps | A waiting step re-checks the database when re-run instead of redoing work. | `skill_send_approved_emails` |
| Server-Sent Events | A long-lived HTTP response the server writes events into; the browser's `EventSource` reads them. | `stream_job()`, `useJobStream.ts` |
| Forward pass (CPM) | An activity starts after its predecessors finish and its equipment arrives; shifts flow downstream. | `tools/schedule.py` |
| TypeDecorator | Teaches SQLAlchemy how to store and load a type (here: UTC datetimes in SQLite). | `UTCDateTime` in `database.py` |

### Problems & solutions
1. **Misleading specialist status.** The Communication Agent showed "completed · 100%" for a step that was really *waiting for approval*. *Fix:* the agent execution status now mirrors the real outcome (`waiting_approval`), and the UI uses the shared plain-language status badge. *Lesson:* a status that's technically true can still mislead users.
2. **`Cannot find namespace 'JSX'`.** React 19 removed the global `JSX` type. *Fix:* `import type { ReactElement } from "react"`.
3. **SQLite "database is locked" risk.** The worker and the API write from different threads. *Fix:* `timeout: 15` in the connection settings (wait instead of failing), WAL mode, and short transactions.
4. **Inconsistent demo schedule.** The Phase 1 dates made the delay maths unrealistic. *Fix:* rebuilt the dates so float values match the logic; the demo DB was regenerated.
5. **Timezones, properly.** Replaced the frontend-only fix with `UTCDateTime`, so the API always sends `+00:00`.

### How to test Phase 2
1. **New Job** → pick an example → **Start Job**. Watch the steps fill in live.
2. Job 1 stops at **Waiting for approval**. Open step 7, then the "Send approved emails" agent card. Nothing was sent.
3. Job 2: open step 3. Note the **conflicting evidence**: the cheapest quote fails the spec.
4. Start Job 3 and press **Pause** quickly. It stops after the current step; **Resume** finishes it without repeating steps.
5. Restart the backend while a job waits: it's still there afterwards.
6. Try something unfamiliar (e.g. "Summarise the concrete pour records"). Amber says it can't match it rather than guessing.

### What to learn next
- How approvals are validated on the server (never trust the button).
- Simulating delayed external events (vendor replies arriving "days" later).
- Timeline UX: turning raw events into a story a first-time user understands.

---

## Phase 3 — Trust & long-running jobs (2026-11-27)

### What we built
- **Approvals** (`services/approvals.py`, `/approvals`): approve or reject with the exact email or record change, the reason and the evidence shown. **The server enforces the rules**: only pending requests can be decided, irreversible actions need `confirm_irreversible=true`, and approving executes nothing directly. The job's own step re-reads the decision from the database and performs the action once.
- **Simulated outside world** (`simulation/`): a persistent "simulated day" clock, per-vendor reply behaviour (fast, slow, changes a delivery date, never replies → 5-day timeout), reminders when approvals wait, and **fault injection** (fail the Nth tool call).
- **Adaptive plans** (`agents/adaptation.py`): vendor replies with new dates → Amber *adds* an "Update project records" step (approval-gated). A changed delivery date → Amber *adds* "Re-check schedule impact". Each addition is logged with its reason.
- **Permitted record updates** (`tools/records.py`): a whitelist of fields Amber may change, each change with its own idempotency key.
- **Job Journey** (`services/journey.py`, `/job-journey`): a plain-language timeline built only from step and event records, plus "What is Amber doing now?", "What happens next?" and "Saved progress".
- **Activity Log** (`/activity`) with filters and CSV export, a **notification bell**, and a pending-approvals badge.
- `python -m app.reset_demo`: rebuild the demo database.

### Key concepts
| Concept | One-line explanation | Where to see it |
|---|---|---|
| Never trust the client | The browser only *asks*; the server checks the state and the confirmation flag. | `decide()` in `services/approvals.py` |
| Separation of decide / execute | Approving records a decision; the worker performs the action later, once. | `skill_send_approved_emails` |
| Idempotent retries | Retrying a failed step can't repeat a successful email (same key → skipped). | `ToolRunner.run()`, fault test |
| Simulated clock | Model "days passing" as data so multi-day behaviour can be tested in seconds. | `simulation/clock.py` |
| Timeouts | Don't wait forever; stop after N days and report who didn't reply. | `REPLY_TIMEOUT_DAYS` |
| Plan adaptation | New facts → new steps, recorded with a reason; never silent edits. | `adaptation.py` |
| Graceful shutdown | Long-lived connections (SSE) must end, or the server can't stop. | `STREAM_SECONDS` in `jobs.py` |
| `Last-Event-ID` | SSE reconnects resume where they stopped, so no events are lost. | `stream_job()` |
| Debouncing | Many events in a burst → one reload. | `useJobStream.ts` |
| CSS grid `min-w-0` | Grid items won't shrink below their content unless you allow it. | `ApprovalCard.tsx` |

### Problems & solutions
1. **Server stuck on "Waiting for connections to close".** An open SSE stream looped forever, so `--reload` couldn't restart. *Fix:* streams end after 15 s and the browser reconnects (resuming via `Last-Event-ID`), plus `--timeout-graceful-shutdown 3`. *Lesson:* every long-lived connection needs an end.
2. **Fault test proved nothing at first.** Failing the *first* email shows a retry, but not "no duplicates". *Fix:* `after=1` fails the *second* send, so the retry must skip the already-sent first email (it did).
3. **Step numbers didn't match.** The header said "9 steps" but the timeline showed STEP 10. *Fix:* "understood" is labelled START.
4. **Approval cards overflowed on phones.** *Fix:* `min-w-0` on the grid item.
5. **My test script changed the wrong dropdown.** The top-bar project picker is also a `<select>`. A testing lesson: target elements precisely (`main select`).

### How to test Phase 3 (about 5 minutes)
1. New Job → first example → Start. Wait for **Waiting for approval**.
2. **Approvals**: approve 3 emails (tick the confirmation) and reject Meridian with a reason.
3. **Job Journey** → Demo controls → **3 days pass**. Watch replies arrive live; one changes a delivery date.
4. Approve the **record update** (reversible, so one click). Watch Amber **add a schedule re-check** and finish.
5. For the failure test: before approving emails, press **Make 2nd email fail once**. Then look in the Activity Log for "Skipped … already completed".
6. Restart the backend while a job waits; it's still there and continues.

### What to learn next
- Reading real files: PDF (PyMuPDF), Word (python-docx), Excel (openpyxl).
- File uploads with FastAPI (`UploadFile`) and safe storage.
- Calling a real LLM through the provider abstraction, and keeping keys secret.

---

## Phase 4 — Documents, settings & real AI (2026-11-27)

### What we built
- **Document parsing** (`services/documents.py`): one `extract()` with five readers: PDF (PyMuPDF), Word (python-docx, including tables), Excel (openpyxl, formula *results*), CSV, TXT (with encoding fallbacks).
- **Real demo files** (`seed/demo_files.py`): Project Alpha's spec, quotes, tracker, schedule, minutes and contacts are real PDF/XLSX/DOCX/CSV files read by the same parsers.
- **Uploads**: type and size checks, safe filenames (no `../` escapes), password and corruption detection, cleanup on failure, and an audit entry for each upload.
- **Projects & Docs screen**: create and edit projects; a document browser with full-text search, filters, preview with highlighting, open/download, delete (with confirmation) and **source references** (which job steps used each file); tables for vendors, submittals, POs, deliveries and the schedule.
- **Global search** in the top bar (documents, jobs, vendors, submittals).
- **Job attachments**: attach files on New Job, and Amber adds a "Read the attached files" step.
- **Settings**: profile, AI model, execution timing, notifications, project defaults, tool integrations, and data & security (including a typed-confirmation demo reset).
- **Real AI providers** (`ai/providers.py`): Gemini, OpenAI and Anthropic over HTTPS, behind one `complete_json()` interface. AI planning and grounded document summaries. An open fallback to rules when there's no key or a call fails.

### Key concepts
| Concept | One-line explanation | Where to see it |
|---|---|---|
| Adapter pattern | One `extract()`; a small reader per format behind it. | `READERS` in `services/documents.py` |
| Multipart upload | Files travel as `multipart/form-data`; the browser sets the boundary, so don't set a JSON header. | `api.uploadDocument`, `UploadFile` |
| Path traversal | A filename like `../../x` could escape the folder; strip it to a safe name. | `safe_name()` |
| Graceful degradation | No key or AI error → rule-based logic, and the job says so. | `plan_job()` in `engine.py` |
| Never trust model output | Validate every skill the AI picks; drop invented citations. | `plan_with_llm()`, `_ai_answer()` |
| Grounding | The AI may only answer from documents we gave it, and must cite them. | `AI_SYSTEM` in `document.py` |
| Secrets management | Keys live only in `.env`; the API reports "key configured: yes/no". | `key_status()`, Settings API |
| Server-side validation | The browser form is a convenience; the server decides what's valid. | `services/settings.py` |
| Test doubles | A *fake* AI model tests the AI paths without network, cost or randomness. | the fake-model test in Phase 4 testing |
| Literal confirmation | Destructive actions need an exact typed word (`RESET`), checked by the server. | `ResetConfirm` |

### Problems & solutions
1. **A corrupt PDF crashed uploads with a 500.** PyMuPDF kept the file open after a failed open, and **Windows refuses to delete open files** (`WinError 32`), so the cleanup crashed. *Fix:* open PDFs from bytes (no file handle) and make cleanup unable to crash.
2. **Error messages leaked server paths** (`D:\project\…`). *Fix:* short, path-free messages for users; the details stay in the server log.
3. **The backend in Terminal 1 stopped auto-reloading** (it kept serving old code: `/api/settings` gave 404). *Lesson:* when behaviour doesn't match the code, check whether the server actually restarted.
4. **A long inline shell script broke on quoting.** *Lesson:* put long code in a file, not inside a `bash -c` string.
5. **`EmailStr` needs `email-validator`.** A Pydantic feature with an optional dependency; added to requirements.
6. **Windows Python and Git Bash disagree about `/tmp`.** Each sees a different folder, so test scripts should use real Windows paths.

### How to test Phase 4
1. **Projects & Docs** → Documents → search "busbar" → open a result: the match is highlighted, and "Open original" opens the real PDF.
2. **Upload** a PDF, Word, Excel, CSV or TXT file. Try an `.exe` or an empty file, which are refused with a clear message.
3. **New Job** → attach a spec PDF → "Check the attached specification and list its key requirements".
4. Top-bar search: "Meridian".
5. **Settings** → set "Pause between steps" to 60, which is refused. Set the AI provider to Anthropic without a key: Amber says it will use its rules.
6. With a real key: add `ANTHROPIC_API_KEY=…` (or the OpenAI or Gemini equivalent) to `backend/.env`, restart, choose the provider in Settings, and press **Test connection**.

### What to learn next
- Writing automated tests with `pytest` (turning today's manual checks into repeatable ones).
- End-to-end acceptance testing against the 16 criteria.
- Performance and polish: loading states, accessibility checks, production build.

---

## Phase 5 — Acceptance testing & polish (2026-11-27)

### What we built
- **Automated test suite** (`backend/tests/`, 33 tests): one test per acceptance criterion (1–15) plus unit tests for parsers, upload safety, the planner, AI safety checks, settings, projects and pause/resume. Run with `.\run-tests.cmd`.
- **Test isolation**: `AMBER_DATA_DIR` redirects the database *and* uploads to a temporary folder; each test starts from a fresh Project Alpha; jobs run immediately in tests instead of on the background thread.
- **Acceptance report**: [docs/ACCEPTANCE.md](ACCEPTANCE.md) maps every criterion to its proof.
- **Polish**:
  - a "Run the 3 demo jobs" card for first-time visitors (real jobs through the real engine);
  - an error boundary, so a crashing screen shows a friendly message instead of a blank page;
  - notification polling pauses in hidden tabs;
  - a global fix for grid overflow on phones.

### Key concepts
| Concept | One-line explanation | Where to see it |
|---|---|---|
| Automated tests | Code that checks your code; run it after every change. | `backend/tests/` |
| Fixtures | Shared setup that pytest hands to tests by parameter name. | `client` in `conftest.py` |
| Test isolation | Each test gets clean data, so tests can't affect each other or your real data. | `AMBER_DATA_DIR`, `reset()` per test |
| Import-time configuration | Env vars must be set *before* importing modules that read them. | top of `conftest.py` |
| Deterministic tests | Remove timing and randomness: run jobs synchronously, use fake AI models. | `worker.submit = run_job` |
| Mutation testing | Break the code on purpose; a good test must fail. | Acceptance report |
| Test the outcome, not a proxy | Count emails actually sent, not database rows. | `test_14` |
| Error boundary | React's safety net for rendering errors. | `ErrorBoundary.tsx` |
| Fix the class, not the instance | One CSS rule instead of patching every grid. | `.grid > *` in `index.css` |
| Page Visibility API | Don't do background work nobody is looking at. | `AttentionContext.tsx` |

### Problems & solutions
1. **A weak test.** `test_14` passed even with duplicate-email protection disabled, because it counted execution rows (the retry re-used a row). *Fix:* count real outbound emails. *Lesson:* a test is only as good as what it actually measures.
2. **Dashboard overflowed on phones once jobs existed.** Long single-line titles made a grid column wider than the screen. Phase 1's check missed it because there were no jobs yet. *Fix:* a global `min-width: 0` for grid items. *Lesson:* test with realistic data.
3. **"Phone menu not visible".** This was a test-timing mistake: I measured during the slide animation. *Lesson:* make sure a failing check is the app's fault before "fixing" it.
4. **Stale console errors.** These were left over from when test servers were stopped. *Lesson:* reload and re-measure before trusting old logs.

---

## Final summary — what you built
Amber Computer is a full-stack AI agent application:
- **Backend:** FastAPI, SQLAlchemy and SQLite, with a planning and execution engine, 5 specialist agents, 16 tools and a background worker. Approvals are enforced on the server, actions can't be repeated, plans adapt to new facts, and jobs recover after a crash.
- **Frontend:** React, TypeScript and Tailwind: 11 responsive screens with live updates over SSE.
- **Documents:** PDF, Word, Excel, CSV and TXT parsing, search and source references.
- **AI:** Gemini, OpenAI and Anthropic behind one interface, with validated output and an open fallback to rules.
- **Quality:** 33 automated tests mapped to the 16 acceptance criteria.

### What to learn next (beyond this project)
1. **Database migrations with Alembic**: change table structure without wiping data (we used `reset_demo`).
2. **Authentication**: real users, logins and per-project permissions.
3. **Frontend tests** with Vitest and Playwright.
4. **Deployment**: Docker, a production server (e.g. gunicorn + uvicorn workers), and PostgreSQL instead of SQLite.
5. **Real integrations**: an email API (e.g. Microsoft Graph or Gmail) replacing the mock mailbox.

---

## Maintenance (2026-11-30): "Demo data" labels removed, PDF library switched

### What changed
- Removed the "Demo data" badge from every screen, the "(demo data)" note in final reports, and the banner line in generated demo files. Sample records, the demo reset, Demo controls and "Simulated" labels are unchanged.
- **Replaced PyMuPDF with pypdf** for reading PDFs, plus a small pure-Python PDF writer (`services/pdf_writer.py`) for the demo PDFs.

### Problem & solution
- **Windows Smart App Control started blocking PyMuPDF's DLL** (`DLL load failed … An Application Control policy has blocked this file`). Earlier this was a one-time check that cleared on retry; this time it persisted, even after reinstalling. The demo reset failed, 30 of 33 tests errored, and PDF upload stopped working.
- *Fix:* use libraries with **no compiled files** (pypdf has 0 `.pyd` files), so there's nothing for Smart App Control to block. PyMuPDF was uninstalled to prove nothing still depends on it. All 33 tests pass, and the switchgear spec still yields all 8 requirements.
- *Why not turn Smart App Control off?* On Windows 11 it can't be turned back on without reinstalling Windows. Changing our code was the safer fix.

### Key concepts
| Concept | One-line explanation | Where to see it |
|---|---|---|
| Compiled vs pure-Python packages | Compiled packages ship DLLs (`.pyd`) that OS security can block; pure-Python ones can't be blocked that way. | `pypdf` vs PyMuPDF |
| PDF structure | Numbered objects + an xref table of byte offsets + a trailer. | `pdf_writer.py` |
| String escaping | `(`, `)` and `\` must be escaped inside PDF strings. | `_escape()` |
| Swappable adapters | Only `_pdf()` changed; every caller kept working. | `services/documents.py` |

---

## Maintenance (2026-12-04): start-up scripts made robust

### What went wrong
- **Backend:** Windows Smart App Control blocked a compiled SQLAlchemy file (`_util_cy`), so the server crashed on start-up with a long traceback.
- **Frontend:** it was fine, but with the backend down it printed a stack trace for every request (`ECONNREFUSED 127.0.0.1:8000`).

### What changed
- **Pure-Python SQLAlchemy** (the `py3-none-any` edition, same code without DLLs). The pre-start check re-applies it automatically if a reinstall ever brings back the compiled one.
- **Plain `uvicorn`** instead of `uvicorn[standard]`: removed 4 optional compiled speed-ups (`httptools`, `watchfiles`, `websockets`, `PyYAML`). Uses `--http h11` and the pure-Python reloader, watching only `backend/app`.
- **`backend/app/preflight.py`** runs before every backend start (about 2 s): installs missing packages, fixes SQLAlchemy, retries then explains blocked DLLs, explains a busy port 8000 (Amber already running vs another program, with its PID), and reports the AI setup without printing keys.
- **`frontend/scripts/preflight.mjs`** runs before every frontend start: checks Node.js, installs packages if missing, detects "already running", and says whether the backend is up.
- **Vite** shows **one** friendly line when the backend is down (instead of a stack trace per request), sends the page a clear 503 message, and never silently moves to another port (`strictPort`).
- Both `.cmd` scripts do first-time setup themselves (Python environment, npm packages).

### Bugs found while testing
1. **The check took about 20 s.** It started a new Python per library. *Fix:* one probe process imports everything (a blocked DLL raises a catchable `ImportError`), so it now takes about 2 s.
2. **"Already running" wasn't detected for the frontend.** Vite listens on `localhost` = IPv6 `::1`, but the check tested IPv4 `127.0.0.1`. *Fix:* check both addresses.
3. **Vite logs proxy errors itself**, in addition to our handler. *Fix:* a custom logger drops only that one repetitive message.
4. **TypeScript needed `@types/node`** to understand the proxy code in `vite.config.ts`.

### Key concepts
| Concept | One-line explanation |
|---|---|
| Preflight check | Verify the environment before starting, and turn cryptic failures into plain instructions. |
| Process isolation for risky checks | Run imports in a child process so a failure can't take down the checker. |
| IPv4 vs IPv6 `localhost` | `localhost` may mean `::1`, not `127.0.0.1`; check both. |
| Idempotent start scripts | Safe to run again at any time: they detect "already running" instead of failing. |
