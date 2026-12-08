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

---

## 2026-12-06 — Research and test plan for the judge roadmap (planning only, no code changed)

### What we did
- Re-read `docs/JUDGE_AUDIT_AND_ROADMAP.md` against the code; ran the suite as a baseline (**33 passed**).
- Searched for prior research and products in the field, and turned each finding into a feature and a test (roadmap §4).
- Wrote a test catalogue of about 70 new tests (roadmap §5.3), added **Phase 0 (test harness)**, and added a **Build → Test → Rebuild** gate to every phase.

### Key concepts
| Concept | One-line explanation |
|---|---|
| pass^k (τ-bench) | The chance an agent gets the same task right in *all* k tries; it measures reliability, not luck. |
| Grounded extraction (ExtractBench) | An extracted value counts only if its citation (page/quote) is also right. |
| MAST failure taxonomy | Multi-agent systems mostly fail from design and **verification** mistakes, not weak models. |
| Calibrated confidence | Confidence a model gives itself is too high; mix several observable signals instead. |
| Reference-class forecasting / P50–P80 | Forecast from how similar past items went, and give a range instead of one date. |
| Test first (red → green → refactor) | A test that never failed has not proven it can catch a bug. |
| Test doubles (FakeLLM) | A scripted stand-in for the AI so tests are repeatable, free and offline. |

### What to learn next
Phase 0: pytest fixtures and markers, `pytest-cov`, `hypothesis` (property-based tests).

---

## 2026-12-06 — Phase 0: test harness ✅

### What we built
| File | What it does | Connects to |
|---|---|---|
| `backend/app/ai/fake.py` | `FakeLLM`: a pretend AI model that plays back a script (JSON, text, tool calls, errors) and records every question it was asked | subclasses `LLMProvider` in `providers.py`, so Amber can't tell it from a real model |
| `backend/app/ai/providers.py` | new `set_provider_override()` hook; `get_provider()` returns the override when one is set | engine, planner and settings all get their model through `get_provider()` |
| `backend/tests/conftest.py` | new fixtures: `fake_llm`, `frozen_clock`, `live_provider`; skips `live` tests without a key | used by every test file |
| `backend/tests/test_harness.py` | 8 tests (+1 live) proving the harness works | — |
| `backend/pytest.ini`, `backend/.coveragerc` | leave out `live` tests by default; coverage must stay ≥ 84% | `run-tests.cmd` passes its arguments to pytest |

### How we followed Build → Test → Rebuild
1. **Tests first:** `test_harness.py` was written before the code and failed (import error: nothing existed yet).
2. **Build:** `fake.py`, the override hook and the fixtures were written; the 8 tests passed.
3. **Regression gate:** the whole suite gave 41 passed.
4. **Mutation check:** four deliberate bugs, all caught. Passing on the first try is exactly when you should check that a test *can* fail.
5. **Rebuild:** removed a duplicate fake from `test_units.py`, and added a safety net so a fake model can't leak between tests.

### Problems and fixes
- **A broken test script could pass silently.** The engine catches `ProviderError` and quietly uses its rules, so if the fake raised that error when its script ran out, a wrong test would still pass. *Fix:* the fake raises `FakeScriptExhausted`, a kind of `AssertionError`. Mutation M1 proves it matters.
- **Live tests could not see the keys,** because `conftest.py` blanks them so normal tests can never spend money. *Fix:* read the keys first, keep them only in the test process, and use them only in `live_provider`.
- **`freezegun`, not `time-machine`:** time-machine ships compiled code, which Windows Smart App Control blocked on this machine before.

### Key concepts
| Concept | One-line explanation |
|---|---|
| Test double / fake | A simple stand-in for something slow, costly or random (here, the AI) so tests are fast and repeatable. |
| Fixture | Set-up code pytest runs for a test that asks for it by name, with clean-up afterwards (`yield`). |
| Marker | A label on a test (`@pytest.mark.live`) used to choose which tests run (`-m live`). |
| Coverage | Which lines the tests actually run. It shows what is *not* tested, not whether tests are good. |
| Mutation check | Break the code on purpose; a good test goes red. |
| Dependency injection (light) | Let code receive its collaborator (the model, the clock) so tests can swap in a fake. |

### How to test it yourself (from `D:\project\AmberComputer`)
- `.\run-tests.cmd` → expect `41 passed, 1 deselected`.
- `.\run-tests.cmd --cov` → expect `Required test coverage of 84.0% reached`.
- `.\run-tests.cmd -m live` → expect `1 passed` with a key, or `1 skipped` with a clear reason without one.
- **Common error:** `run-tests.cmd : The term 'run-tests.cmd' is not recognized…` (2026-12-06). PowerShell does not run files from the current folder unless you write `.\` in front. This is a safety rule, so a planted file can't pretend to be a real command. Fix: type `.\run-tests.cmd`. The same applies to every `.cmd` script here. Activating the venv is **not** needed: the script uses `backend\.venv\Scripts\python.exe` itself.
- **Common error:** `ModuleNotFoundError: freezegun` means the new test tools are not installed. Fix: `backend\.venv\Scripts\python -m pip install -r backend\requirements-dev.txt`.

### Next
Phase 1: the MCP server, so Amber can connect to us. Concepts: the MCP protocol, stdio transport, JSON schemas as contracts, async tests with an in-memory MCP client.

---

## 2026-12-06 — Phase 1: MCP server ✅

### What we built
| File | What it does | Connects to |
|---|---|---|
| `backend/app/mcp_server.py` | 8 MCP tools (`submit_job`, `get_job_status`, `decide_approval`, …), plus a stdio entry point (`main`) | calls the same services as the REST routes |
| `backend/app/contracts.py` | `AgentEnvelope` and `EvidenceRef`: the one result shape every tool returns | used as each tool's output schema |
| `backend/app/services/jobs.py` | `create_job()`, moved out of the REST route | REST `POST /api/jobs` **and** MCP `submit_job` |
| `backend/app/services/approvals.py` | `approval_view()`, `decide_and_continue()`, moved out of the route | REST decision endpoint **and** MCP `decide_approval` |
| `backend/app/simulation/service.py` | `continue_jobs()`, `advance_and_continue()`, moved out of the route | REST `/simulation/advance` **and** MCP `advance_simulation` |
| `backend/app/workers/lock.py` | an OS file lock: only one process may run jobs on a data folder | taken in `main.py` start-up and in stdio `main()` |
| `backend/app/main.py` | takes the lock, runs the MCP session manager, mounts `/mcp` | — |
| `mcp-server.cmd` | launches the stdio server (prints nothing else: stdout is for MCP) | MCP clients that start a command |
| `backend/tests/test_mcp.py` | 16 tests: in-memory MCP client, real stdio processes, the HTTP endpoint | — |

### Problems and fixes
1. **Two processes running the same job.** At start-up the worker re-runs every job marked "in progress" (crash recovery). A stdio MCP server started next to the web backend would "recover" jobs the backend was still running. *Fix:* an operating-system file lock. The second process refuses with a clear message, and a crashed process frees the lock by itself.
2. **"Attempted to exit cancel scope in a different task".** The MCP test client runs a background *task group*, which must start and end in the same task. A pytest `async` fixture starts it in one task and cleans up in another. *Fix:* open the connection inside each test (`async with connect() as mcp:`).
3. **My test expected an email after one approval, and got none.** Not a bug: a step sends only after **all** its approvals are decided (the existing `test_08` shows this). *Fix:* the test decides the rest. Lesson: when a new test fails, first ask whether the test or the code is wrong.
4. **The job never finished in my flow test.** The scenario has one vendor (Meridian) that **never** replies, and Amber gives up after 5 simulated days. *Fix:* advance 3 days, then 3 more. The test now also covers "vendor goes silent".
5. **A too-broad text replacement** changed `advance_and_continue(db,` while I was renaming `_continue(db,`. It was spotted in the diff before running. Lesson: search for whole names, not fragments.
6. **Forgot `mcp` in `requirements.txt`.** It was installed locally, so every test passed, but a fresh clone would break. The Phase 7 clean-clone test (T7-03) is designed to catch exactly this.

### Key concepts
| Concept | One-line explanation |
|---|---|
| MCP (Model Context Protocol) | A standard way for an AI agent to discover another program's tools (name + description + JSON schema) and call them. |
| Transport: stdio vs streamable HTTP | stdio = the client launches us and talks over stdin/stdout; HTTP = the client calls a URL. Same tools either way. |
| Stateless HTTP | Each request stands alone; the state lives in the database, so restarts and many clients are simple. |
| Output schema / envelope | One result shape for every tool, so the caller can handle any answer the same way. |
| Service layer | Rules live in one function that every "door" (REST, MCP) calls; the doors only translate errors. |
| File lock | The OS guarantees only one holder at a time, and frees it if the process dies. |
| Blocking vs the event loop | Slow database work runs in a thread (`anyio.to_thread`), so one slow call can't freeze the server. |
| DNS rebinding | A trick where a web page makes your browser call `localhost`; refusing foreign `Host` headers (HTTP 421) blocks it. |

### How to test it yourself (from `D:\project\AmberComputer`)
- `.\run-tests.cmd` → expect `57 passed, 1 deselected`.
- `.\run-tests.cmd -k mcp -v` → only the 16 MCP tests, by name.
- **Try it with Claude Code:** start `.\start-backend.cmd`, then in another terminal run `claude mcp add --transport http amber-computer http://localhost:8000/mcp`, and ask Claude to "list Amber Computer's projects and submit a job".
- **Common error:** running `.\mcp-server.cmd` while the backend runs → *"Amber is already running on this data folder"*. That's correct: use the URL instead.

### Next
Phase 2: a real agent loop. The model calls tools itself, sees the results, and decides the next step, so it can do jobs the 17 fixed skills can't. Concepts: function/tool calling, the ReAct loop, step budgets, why safety rules live outside the model.

---

## 2026-12-06 — Phase 2: the real agent loop ✅

**The problem we fixed (audit R2):** Amber was a *router*. Every job had to fit one of 17 fixed skills, so *"Which POs have no matching delivery record?"* became a keyword search. Now an AI model can call Amber's tools itself, look at the results and work out jobs that nobody wrote a skill for.

### What we built
| File | What it does | Connects to |
|---|---|---|
| `backend/app/agents/loop.py` | **The agent loop.** Ask the model → run the tool it picks → show it the result → repeat until it calls `finish`. Every guardrail lives here, in code. | called by the Analyst Agent; uses `ToolRunner`, `request_approval` |
| `backend/app/agents/specialists/analyst.py` | **Analyst Agent**, a new specialist with one skill, `investigate`. Without an AI model it says so instead of guessing. | registered in `specialists/__init__.py` |
| `backend/app/agents/skills.py` | new skill `investigate`. The AI planner picks it when no fixed skill fits. | `planner.py` (the prompt now mentions it) |
| `backend/app/models/agent_turn.py` | **AgentTurn** table: one row per loop turn (tool, arguments, result), so a restart resumes at the next turn | `models/__init__.py`; created automatically at start-up |
| `backend/app/tools/query.py` | new read tools: `query_records` (any table, with filters), `get_today`, `days_between` | registered in `tools/__init__.py` |
| `backend/app/tools/schema.py` | turns each tool's Python signature into a JSON schema the model can read | used by the loop |
| `backend/app/ai/providers.py` | `ToolCall` + `complete_with_tools()` for Gemini, OpenAI and Anthropic, with a pure translator per company | the loop calls `provider.complete_with_tools()` |
| `backend/app/ai/fake.py` | the scripted model can now also be a *function* that reads the real tool results | tests |
| `backend/app/mcp_server.py` | `needs_human` is also true when a step finished but needs a person (budget used up, data missing) | — |
| `frontend/.../JobWorkspacePage.tsx` | shows "Planned with Amber's offline rules (no AI model)" or "Planned by an AI model (…)" | `plan.mode` from `job_views.py` |
| `backend/tests/test_agent_loop.py` | 19 offline tests + 3 live ones (T2-01…T2-13, T2-L1) | — |

### How one loop turn works
```
the model gets: system rules + the user's job + every earlier turn
  → replies ToolCall("query_records", {"table": "purchase_orders"})
  → loop checks: does the tool exist? are the arguments valid? is it an outside action?
  → ToolRunner runs it (logged, traceable) → result wrapped as <tool_result trust="untrusted-data">
  → AgentTurn saved in the SAME commit as the result → next turn
  → finally ToolCall("finish", {answer, result_ids, cited_ids, missing_information, confidence})
  → every cited id must be a record a tool really returned, or it is dropped
```

### How we followed Build → Test → Rebuild
1. **Tests written against the plan.** All 18 passed on the first run, which is a reason to be suspicious, not to celebrate.
2. **Mutation check:** 11 deliberate bugs, each caught by the right test. The bugs: outside actions run directly, citations not checked, saved turns not reloaded, no step budget, unknown tool crashes, tool errors not sent back, no injection cap, results not marked untrusted, Gemini signature dropped, bad arguments not checked, everyday references ignored.
3. **Live test against Gemini** found 2 things the fake model could not:
   - **A bug:** `read_schedule` returns activities by `code` (A1020) with no `id`. My checker threw away real evidence as "invented". *Fix:* citations may use the references people use (PO-1006, SUB-004, A1020). A new offline test keeps it fixed.
   - **A design flaw:** I had one list, `cited_ids`, for two things: *the answer* (the POs that match) and *the evidence* (everything checked). The real model filled it with every record it read. *Fix:* `result_ids` (the answer) is now separate from `cited_ids` (the supporting evidence).
4. **Live result after the rebuild:** 3 of 3 jobs passed in about 28 s in total, on Gemini Flash.
   - PO question: exactly `PO-1006`, in 2 tool calls, about 6 s.
   - Look-ahead: steel L3 plus AHU and busway. Their delays are bigger than their float, which is a fair engineering reading. The fire pumps were also included, which is wrong (62 days of float).
   - Open items: 5 tool calls, about 12 s.

### Problems and fixes
1. **`\n` escaping in a quoted heredoc.** Python edits written inside `<<'EOF'` kept a literal `\\n`, so 2 of my anchors didn't match. The assert in the edit helper stopped it safely. *Fix:* the Edit tool for multi-line text that contains escapes.
2. **How to simulate a crash.** An ordinary `Exception` is caught by the engine's retry logic, so it isn't a real crash. *Fix:* a `BaseException` subclass (like the process being killed). The test runs `run_job` directly, then calls `worker.recover()` exactly as start-up does.
3. **Gemini quirks.**
   - It rejects an object schema with no properties, so no-argument tools leave `parameters` out.
   - Newer models return a `thoughtSignature` that must be sent back unchanged. It is stored on the turn.
4. **An ambiguous question can't have one exact answer in a live test.** "Affecting the critical path" has two fair readings. The live test requires only what is right under both readings and prints the rest for a person to judge.

### Key concepts
| Concept | One-line explanation |
|---|---|
| Tool / function calling | The model answers with "call tool X with these arguments" instead of text; our code runs it. |
| ReAct loop | Reason → act (call a tool) → observe (read the result) → repeat. |
| Step budget | A hard limit on turns (15), so a confused model stops and asks a person instead of looping (and costing money) forever. |
| Guardrails outside the model | Prompts are advice, and a model can be confused or manipulated. Code is a rule. Approvals, budgets and citation checks are all in code. |
| Prompt injection | Text in a document that tries to give the AI orders. Tool results are marked as untrusted data. After such text is seen, only one *flagged* action request is allowed. |
| Provider-neutral messages | Amber keeps one conversation format; small translators convert it for each company's API. |
| Resume by replay | Each saved turn is replayed to rebuild the conversation; only the next turn costs a model call. |
| Mutation testing | Break the code on purpose. If no test fails, the tests are too weak. |

### How to test it yourself (from `D:\project\AmberComputer`)
- `.\run-tests.cmd` → expect `76 passed, 4 deselected`.
- `.\run-tests.cmd -k agent_loop -v` → only the Phase 2 tests, by name.
- `.\run-tests.cmd -m live -s -k t2_l1` → the 3 new jobs with your real model; prints each answer and the tools it chose (costs a few cents).
- **In the app:** with a key set (Settings → AI model), start a job *"Which POs have no matching delivery record?"*. The plan shows **Analyst Agent → Work it out with project data**. The Activity Log shows every tool it called.
- **Common confusion:** with no key, the same job is planned by the rules and gets a delivery review instead. The Job Workspace now says *"Planned with Amber's offline rules"*. That's the honest fallback, not a bug.

### Next
Phase 3: document and reply understanding with real citations (page and line), so answers point at the exact place in a PDF or email.

---

## 2026-12-06 — Phase 3: documents, replies and real citations ✅

**The problems we fixed (audit R4, R5, R7):**
- Amber "read" specs with **8 regexes written only for switchgear**. A chiller spec gave zero requirements.
- Bids were compared from **pre-filled database rows**, not the bid PDFs.
- Vendor replies arrived **already parsed as JSON**, so Amber never actually read an email.
- Evidence pointed at **a whole file**, not a page or a sentence.

### What we built
| File | What it does | Connects to |
|---|---|---|
| `backend/app/citations.py` | **EvidenceRef**: the one shape for evidence. A document citation *must* have `page` + `quote` (rejected otherwise). `grounded()` checks the quote really is on that page. | everything that cites; the verifier |
| `backend/app/extraction/units.py` | Units and dimensions: 65 kA = 65 000 A, 14 weeks = 98 days. Money keeps one dimension per currency (no exchange-rate guessing). | comparator, readers |
| `backend/app/extraction/domain.json` | Domain knowledge as **data**: ordered scales (Form 1…4b, IP digits, NEMA, accuracy class), standards pattern, synonyms ("lead time" ≈ "delivery"), the cue words, and the usual reading of values with no wording. | `mentions.py`, `compare.py` |
| `backend/app/extraction/mentions.py` | The **general rules reader**. It finds every number-with-unit, scale value and named standard, with its label, operator, page and exact clause. Nothing in it knows any trade. | requirements, offers |
| `backend/app/extraction/requirements.py` | Requirement extraction: rules reader + **AI reader** (schema-constrained JSON, every item grounded) + **second opinion** (`cross_check`). | Document agent |
| `backend/app/extraction/offers.py` | Reads a **bid document** against the requirements (rules or AI), plus price, lead time and reference. | Procurement agent |
| `backend/app/extraction/compare.py` | **One general comparator**: ≥ ≤ = with unit conversion, ordered scales, standards. "Not stated" = unknown, not fail. A disputed value is unknown too. | Procurement agent, tool `check_offer_against_spec` |
| `backend/app/extraction/replies.py` | **Reply understanding**: free-text email → dates, ranges, conditions, conflicts, confidence. The AI version is checked by code. | Communication agent |
| `backend/app/safety.py` | The injection pattern, now shared by the agent loop and the reply reader. | `loop.py`, `replies.py` |
| `backend/app/simulation/*` | The simulator now writes **plain-text emails** (firm, ISO or vague style). What it *meant* is kept only as `simulator_truth`, for tests; Amber never reads it. | Communication agent reads `EmailMessage.body` |
| `backend/app/agents/verifier.py` | New check: **"Quotes are found on the cited page"**. It re-reads the source independently. | every step |
| `backend/app/agents/reporter.py` | Report evidence lines now read `Spec.pdf, p.1: "Main busbar 4000 A minimum"` | — |
| `backend/app/seed/*`, `pdf_writer.py` | 2-page switchgear spec, plus a 3-page **chiller spec** and a 2-page **transformer datasheet**; the PDF writer supports page breaks (`\f`) | demo data |
| `backend/eval/bench.py` + `eval/labels/*.json` | **AmberBench (start)**: hand-written answer keys for 3 specs (33 requirements) and a scorer: value correct, citation correct, fabricated | test T3-E, live T3-L1 |
| `frontend/.../StepList.tsx` | cited passages are shown as quote blocks with the file, page and "✓ checked" | — |
| `backend/tests/test_documents.py` | 53 offline tests + 1 live (T3-01…T3-13, T3-E, T3-L1) | — |

### The idea in one picture
```
spec PDF ──► rules reader (general) ──┐
         └─► AI reader (JSON schema) ─┴─► grounding: is the quote on that page? ─► second opinion ─► requirements
bid PDF  ──► offer reader ──► comparator (units, scales, standards) ──► pass / fail / unknown, each with its quote
email    ──► reply reader ──► firm date → proposed update (approval) | vague / conflicting / wrong sender → a person
```

### How we followed Build → Test → Rebuild
1. **First test run: 35 of 40 passed.** The 5 failures were real bugs:
   - "NFPA 20." kept its full stop;
   - a sentence about PO-1009 (never asked) was given to the busway;
   - "Our logistics team says 4 January…" names no item, so the conflict was missed. *Fix:* a sentence with no reference continues the previous one.
   - The other two were test mistakes.
2. **Coverage fell to 84.9%.** The untested parts were exactly the AI paths. Testing them found 2 more bugs in reading ratios ("COP 6.3 **at** full load" was refused, and a quote lost its first character).
3. **Mutation check: 17 of 19 at first.** The two survivors showed missing tests: a bid that names a standard but says the certificate is "to follow", and "No-load losses" being taken as the answer for "Load losses". After the new tests: 19/19, and 21/21 later.
4. **The live run (Gemini Flash) was the most useful step.** The first live score was **72.7%**:
   - the model skipped plain ratings (415 V, 50 Hz);
   - it wrote unit `"COP"`;
   - my scorer was too strict about quotes;
   - the model and the rules reader *guessed* differently whether "Form 4b" or "65 kA" means "exactly" or "at least".
   *Fixes:* the pipeline is scored as Amber really runs it (AI + second opinion); a named ratio is accepted; quotes are compared by overlap. **Unworded operators became domain data that both readers follow**, marked as an assumption in the result.
5. **The live run also found a safety bug in the reply reader.** The model named the item "LV busway sections" instead of "PO-1004". Its answer was correctly refused, and then the vague date **vanished with no flag**. *Fix:* lenient item names, plus the rules reader as a safety net ("an AI silence never hides a date"). Offline regression tests keep all of these fixed.
6. **Final live result:**
   - **97.0%** of 33 labelled requirements correct, both value and citation;
   - **0 fabricated citations**;
   - the vague reply was read as 17–23 Dec, conditional, 35% confidence, and handed to a person.

### Problems and fixes
1. **`"\f".strip() == ""`.** Python treats a form-feed as whitespace, so my page-break check never fired and every PDF had one page. *Fix:* test for `"\f" in line`.
2. **A title merged with the next heading** ("TX-01 datasheet - 2500 kVA … TRANSFORMER DATASHEET"). *Fix:* a short line with no full stop is a heading and ends a sentence.
3. **"No-load losses" vs "Load losses"** got the same key. *Fix:* hyphenated words stay whole (`no-load`).
4. **Python escapes inside heredocs** broke 2 edits again. *Fix:* the Edit tool for anything with regex backslashes.

### Key concepts
| Concept | One-line explanation |
|---|---|
| Citation grounding | A citation is only accepted if its quoted words are really on its page. "The file exists" is not evidence. |
| Schema-constrained extraction | The model must answer in a fixed JSON shape. Code then validates every field instead of trusting it. |
| Second opinion | Two independent readers. Agreement raises trust; disagreement goes to a person, and neither reading is trusted until then. |
| Unknown ≠ fail | A bid that doesn't state something is not non-compliant; it is not *proven* compliant. |
| Domain data vs code | "Form 4b is better than 3b" is knowledge, so it lives in a JSON file that can grow without code changes. |
| Hedge detection | "around", "should", "subject to" lower confidence; a vague date becomes a range and a question for a person. |
| Answer key (evaluation) | Hand-written expected answers let us *measure* a reader (93.9% → 100% rules, 72.7% → 97.0% live) instead of believing it. |

### How to test it yourself (from `D:\project\AmberComputer`)
- **First reset the demo data**, because there are new documents: `.\reset-demo.cmd`.
- `.\run-tests.cmd` → expect `129 passed, 5 deselected`.
- `.\run-tests.cmd -k documents -v` → only the Phase 3 tests, by name.
- `cd backend` then `.\.venv\Scripts\python -m eval.bench` → the extraction score per document (rules reader).
- `.\run-tests.cmd -m live -s -k t3_l1` → the AI reader on the 3 specs + a vague reply (a few cents).
- **In the app:**
  - Run the switchgear demo job and open *Establish the technical requirements*: each requirement shows its page and quote, with **✓ checked**.
  - Then upload your own bid PDF (Documents → type *quotation*, with "switchgear" in it) and run the job again; your bid appears in the comparison.
  - Run the submittals demo, approve, and press *3 days pass* twice. Voltline's vague reply is **not** applied; the report says "Ask Voltline … to confirm a firm date".

### Next
Phase 4: a real conductor. Specialists get contracts and some run as separate services; the goal flow is *"order the 480 V switchgear by date X within budget Y"*; and a deliberately imperfect specialist must be caught when it disagrees with the others.

## 2026-12-07 — Phase 4: conductor, specialist contracts, disagreement handling ✅

**The problems we fixed (audit R3, R8):**
- The specialists were Python classes in one process that passed dicts to each other. Nothing said **what each takes in and gives back**, so a missing key surfaced as a crash (or as silently reading nothing).
- Nothing could express "a specialist is **wrong**". Two specialists never answered the same question, so a disagreement could not even happen.
- There was no goal flow: *"ordered by <date> within budget X"* meant nothing to Amber.
- The verifier was **partly circular**. For overdue submittals it re-ran the same rule and compared only the **count**, so a wrong rule that kept the count could pass.

### What we built
| File | What it does | Connects to |
|---|---|---|
| `backend/app/agents/contracts.py` | A **contract** for every skill: input model (step parameters), output envelope (shared: status, findings, evidence with the Phase 3 citation rule, confidence 0–1) and the skill's own `data`, with a **version**. `check_input` and `check_output` raise `ContractError`. | the engine checks both on every step |
| `backend/app/remote/contracts.py` | Contracts for the **remote** specialists: `LeadTimeIn` → `LeadTimeOut` (a date **range**), `lead_time_estimate@1.0`. Two specialists share one contract, so their answers can be compared directly. | server, client, MCP tools |
| `backend/app/remote/specialists.py` | **Lead-Time Estimator**: *deliberately imperfect*. It counts the quoted weeks from the order date and ignores conditions. **Delivery History Analyst**: an independent method (when the lead time really starts, plus the supplier's past delays). Plain functions, no database. | only through the server |
| `backend/app/remote/server.py` | A **separate program** hosting them: `python -m app.remote.server --port 8765`. `/contracts`, `/specialists/{name}`. A version mismatch gives 409, bad input 422. | `start-specialists.cmd` |
| `backend/app/remote/client.py` | The **only door** Amber uses. HTTP when `SPECIALIST_SERVICE_URL` is set, else in-process through the *same* handler. Timeout plus retries with back-off; a mismatch is never retried. | the conductor, MCP tools |
| `backend/app/agents/conductor.py` | **Amber as conductor.** It asks both specialists about every offer. They agree when they reach the same verdict *and* their ranges overlap. Otherwise a **tie-break** re-reads the bid's own lead-time sentence, a `SpecialistConflict` is **recorded**, and a person is asked when the decision depends on it. | engine (`check_lead_times` step) |
| `backend/app/models/conflict.py` | `specialist_conflicts` table: claims (who said what, and why), tie-break, resolution, outcome | journey, PO approval |
| `backend/app/agents/invariants.py` | Things that must **always** hold: totals add up, dates in order, nothing over budget | the verifier |
| `backend/app/agents/verifier.py` | **Independent re-derivation**: its own query, the database's own date maths, its own definition of "outstanding", compared **item by item**. Plus invariants, and "every disagreement is recorded and handed to a person". | every step |
| `backend/app/agents/planner.py` | `parse_goal()`: *ordered by*, *delivered by*, *within budget*, *480 V* become step parameters. In `build_plan`, so the rules planner and the AI planner both get them. | goal flow |
| `backend/app/agents/specialists/procurement.py` | The recommendation **excludes over-budget** offers (and says why), prefers offers that arrive in time, and flags "request 480 V vs spec 415 V". New **`draft_purchase_order`** step: approval-gated, irreversible, re-entrant. | tool `issue_purchase_order` (refuses to go over budget itself) |
| `backend/app/mcp_server.py` | Two new tools, **one per remote specialist**, whose input schema *is* the contract model | Amber or any MCP client |
| `backend/app/services/journey.py` + `frontend/.../ConflictTrail.tsx`, `Timeline.tsx`, `JobJourneyPage.tsx` | The Job Journey shows the **plan**, **who handled each step**, **how its output was checked**, **which specialists were consulted** (and whether over HTTP), and the **conflict trail** | — |
| `frontend/.../ApprovalCard.tsx`, `SpecialistsPage.tsx` | A purchase-order approval shows its summary and **"Read before approving"** warnings; remote specialists carry a "Separate service" badge | — |
| `backend/tests/test_conductor.py` | 33 offline tests + 1 live (T4-01…T4-10, T4-L1) | — |

### The idea in one picture
```
goal ──► planner (parse_goal) ──► spec ─► quotes ─► CHECK DELIVERY DATES ─► recommendation ─► PO draft ─► YOUR approval
                                                      │
                     ┌────────────────────────────────┴───────────────────────────────┐
                     ▼  (HTTP, contract lead_time_estimate@1.0)                        ▼
          Lead-Time Estimator (quick, flawed)                    Delivery History Analyst (independent)
                     └──────────────► agree? same verdict AND overlapping ranges ◄─────┘
                                         no ─► tie-break: re-read the bid's sentence ─► conflict RECORDED
                                                 ─► decision depends on it? ─► a PERSON is asked
```

### How we followed Build → Test → Rebuild
1. **Tests first.** I wrote 29 tests, and 28 failed (plus 4 errors) for the right reason: the code didn't exist yet. The one that passed checks that Amber never imports the specialists directly, which can't fail while there's no specialist code to import.
2. **Build.** One real bug: the client looked up a setting called `specialist_url`, but `config.py` names it `specialist_service_url`. After that, 29/29 passed, and the whole suite gave 158 passed.
3. **Mutation check: 26 deliberate bugs, 21 caught at first.** The 5 survivors each showed a missing test:
   - **M20, a safety gap:** *"place the PO while the approval is still pending"*. My tests covered the first run and the run after a decision, but never a re-run **while waiting** (what a restart does). A new test re-runs the job twice while waiting: nothing is ordered.
   - **M14:** the history analyst could ignore the supplier's track record. In the demo the condition alone was enough, so nothing noticed. New test with explicit slip days.
   - **M4 and M5:** the agreement rule only met the demo data. I moved it into its own function, `agrees()`, and tested its edge cases directly: overlapping but different verdicts, and the same verdict but far apart.
   - **M2:** the engine stopped checking inputs. My test had called the contract directly, never through a job. A new test makes the planner produce `min_days_overdue = -3`, and the step is refused.
   - Result: **26/26 caught**.
4. **Live run (Gemini Flash) found two real reader bugs from Phase 3:**
   - The AI read *"65 kA for 1 s"* as a 1-second withstand time, but Amber had **no seconds unit**, so it became a unitless number. The bid's compact *"65 kA/1 s"* was not read at all, because nothing after a "/" was read as a value, and the "1 s" then got the label "kA/". *Fix:* a new **duration** dimension (s, ms), kept apart from lead times in days; a value may follow "unit/"; the half after the slash has no label of its own.
   - The AI wrote unit "S" next to the class "0.5S", shown as "at least 0.5S S". *Fix:* a scale value has no unit.
   - **And one wrong test expectation (mine):** with the AI reading the spec, it also requires "3-phase", which neither bid states. *Unknown ≠ compliant* (our Phase 3 rule), so Amber correctly drafted **no** purchase order and said why. My live test had assumed a PO would always appear; it now checks the real rule: never order an unproven bid.
5. **Regression after the fixes:** 163 passed, coverage 87.52%, AmberBench still 100% / 0 fabricated, all 26 mutants caught again.

### Problems and fixes
1. **A setting name mismatch** (`specialist_url` vs `specialist_service_url`). *Fix:* an explicit name map in the client. *Lesson:* one name per setting, written in one place.
2. **`time.sleep` inside an async web route** would have frozen the whole test server. *Fix:* `await asyncio.sleep`.
3. **`job.plans and {...}`** returns `[]` (not `null`) when there's no plan. *Fix:* `{...} if job.plans else None`.
4. **Heredoc escapes, again:** a `\n` inside a test string became a real line break. *Fix:* the Edit tool for anything with backslashes.

### Key concepts
| Concept | One-line explanation |
|---|---|
| Service contract | A versioned promise about inputs and outputs. Both sides check it, so a change on one side cannot silently break the other. |
| Orchestration vs choreography | Here, one **conductor** (Amber) decides who is asked and combines the answers. In choreography, services would react to each other with no one in charge. |
| Independent methods | Two specialists answering the same question **differently**. If they used the same method, their agreement would prove nothing. |
| Tie-break by evidence | When they disagree, don't ask a third opinion; go back to the **source** both relied on. |
| Escalation | A disagreement that changes the decision goes to a person, with who said what and why. A settled one is recorded, not hidden. |
| Re-derivation vs re-run | A verifier that re-runs the producer's rule can't catch a wrong rule. Re-deriving with its own method, item by item, can. |
| Invariant | Something that must hold for **any** correct answer (dates in order, within budget). It needs no second opinion. |
| Defence in depth | The PO tool refuses to go over budget **itself**, even if every step before it got it wrong. |
| Resilience | Down or slow means retry with back-off, then `needs_human`. A job never hangs and never guesses. |

### How to test it yourself (from `D:\project\AmberComputer`)
- **Reset the demo data first** (the Voltline bid gained a condition): `.\reset-demo.cmd`.
- `.\run-tests.cmd` → expect `163 passed, 6 deselected`.
- `.\run-tests.cmd -k conductor -v` → only the Phase 4 tests, by name.
- `.\run-tests.cmd -m live -s -k t4_l1` → the real model plans and reads the goal job (a few cents).
- **In the app (two terminals as usual, plus an optional third):**
  1. Optional: `.\start-specialists.cmd`, then add `SPECIALIST_SERVICE_URL=http://127.0.0.1:8765` to `backend\.env` and restart the backend.
  2. New Job → *"Get the 480 V switchgear package ordered by 2027-03-15 within budget USD 400,000"*.
  3. **Job Journey**: the plan card, then *Check delivery dates* with "Asked Lead-Time Estimator · separate service", and the **"Specialists disagreed"** card. It shows who said what, Amber's re-check (the bid's *"…after approval of general arrangement drawings"*) and *Handed to you*.
  4. **Approvals**: the purchase order, with **Read before approving** warnings (the disputed date, and 480 V vs 415 V). Reject it, and nothing is ordered.
  5. **Specialists**: the two remote specialists carry a *Separate service* badge.

### Next
Phase 5: the trust layer. Confidence computed from evidence (no more hard-coded 0.85), a configurable threshold that pauses a job and asks a clear question, and **one clock** for the whole app (the audit's R9).

## 2026-12-07 — Phase 5: the trust layer (honest confidence, asking a person, one clock) ✅

**The problems we fixed (audit R6, R9):**
- **Confidence was typed in by hand.** About 40 numbers like `confidence=0.85` were spread across the specialists. They looked precise but measured nothing, so "85% sure" told you nothing.
- **Low confidence changed nothing.** The verifier added a warning, and the job carried on as if it were sure.
- **Two clocks.** The simulator could fast-forward "3 days", but the tracker, the alerts and the specialists still asked the computer's calendar. So after "3 days pass", nothing became more overdue.

### What we built
| File | What it does | Connects to |
|---|---|---|
| `backend/app/clock.py` | **One clock.** `today(db)` = the calendar date + simulated days. `calendar_today()` is only for the seed. | every business date (13 places switched) |
| `backend/app/agents/confidence.py` | `assess(result, verification, inputs_age_days)` starts at **0.95** (Amber never claims certainty) and multiplies by one **named factor** per reason to trust it less: unreadable file, partly done, missing information, sources disagree, vague replies, needs a person, unconfirmed assumptions, no sources, undecided checks, invented citations dropped, no record read, verifier warnings, data older than 3 days, and (weighted lightly) the AI's own rating. Each factor becomes a reason a person can read. | the engine, after verification |
| `backend/app/agents/engine.py` | Scores every result. Below the **threshold** (Settings → Execution, default 0.6) it **keeps the work**, sets the step to `waiting_input` and asks. When the answer comes, it finishes the step **from the saved result** (no work redone), adds the answer as an assumption plus a "person" reason, and carries on. Each step records `as_of`, the day its facts were true. | `services/clarifications.py` |
| `backend/app/models/clarification.py` + `services/clarifications.py` + `api/routes/clarifications.py` | The question (with confidence, threshold and reasons), and `POST /api/clarifications/{id}/answer` with `proceed: true` (continue) or `false` (pause the job). Answering twice gives 409. | worker, MCP |
| `backend/app/mcp_server.py` | `list_questions` and `answer_question`; `needs_human` is true while a question is open | any MCP client |
| `backend/eval/calibration.py` | Do the numbers **mean** anything? 300 seeded vendor replies, read by Amber's real reply reader, checked against what a stated world model says really happened. Reports accuracy per level and a **Brier score**. | `python -m eval.calibration` |
| Frontend: `QuestionCard.tsx`, `ApprovalsPage`, `JobWorkspacePage`, `StepList`, `SettingsPage`, status icons and labels | The question appears in the job and on Approvals, with "Continue" and "Stop the job". Each step shows **"Why Amber is N% sure"**, and the threshold can be changed in Settings. | — |
| `backend/tests/test_trust.py` | 15 tests, T5-01…T5-07 | — |

### The idea in one picture
```
step result ─► verifier ─► confidence = 0.95 × (one factor per reason) ─► below the threshold?
                                                                            no  ─► save, next step
                                                                            yes ─► keep the work, ASK
                                         answer: "continue" ─► finish from the saved result (nothing redone)
                                         answer: "stop"     ─► job paused, your words in the status
```

### How we followed Build → Test → Rebuild
1. **Tests first:** 13 tests, all failing because the modules did not exist yet.
2. **Build, one piece at a time, re-running the old suite after each:**
   - After the clock change: 163/163 still passed. Isolating each change makes a breakage easy to trace.
3. **The new scoring made 13 old tests fail. Each pause was looked at before any test was changed:**
   - **Justified pauses (the tests were updated to *show* the question being asked and answered):**
     - Goal job: the request says 480 V, the spec says 415 V → 52%.
     - The AI ran out of tool calls → 56%.
     - An invented citation was dropped → 35%.
   - **Pauses that revealed scoring mistakes of mine:**
     - **Double counting.** The vague vendor date was counted as both "vague reading" and "needs a person". "No sources" was counted by me *and* by the verifier's evidence warning. *Fix:* each fact counts once, and the verifier decides "no sources" (it knows which steps, like drafts, need none).
     - **A penalty that was too strong.** Each vague date multiplied by 0.85. But Amber *read* the email correctly; the uncertainty is the vendor's, and the step already refuses to apply the date. *Fix:* one flat ×0.9.
     - **An approved email wasn't counted as a tool call.** So "Email sent" looked like an answer from nowhere. *Fix:* approved actions whose result is on record count.
   - **One real bug:** the new `as_of` field broke the strict output contract (`extra="forbid"`), so the contract caught my own change. *Fix:* added it to `StepOutput`.
4. **Calibration found a flaw in my world model, not in Amber.** The first run said "medium" answers (60%) were right 93% of the time. That was because I had assumed vague "around the 20th" promises never slip. That's unrealistic, so I gave them a 30% slip chance and **wrote the assumption down** in `BEHAVIOUR`. Result:

   | level | n | Amber says | actually right |
   |---|---|---|---|
   | high | 90 | 90% | 91% |
   | medium | 102 | 60% | 60% |
   | low | 108 | 35% | 44% |

   Brier score **0.197**; always claiming 100% would score 0.367.
5. **Mutation check: 21 deliberate bugs, 19 caught at first.** The 2 survivors each showed a missing test:
   - **M10, a safety gap:** *"carry on while the question is still open"*. No test re-ran the job **while it waited for the answer** (what a restart does). It's the same lesson as Phase 4's M20, in a new place. A new test re-runs the job twice while waiting: it keeps waiting.
   - **M21:** *"turn an approval step into a question too"*. No low-confidence step that waits for approval had been tested. A new test sets the threshold to 0.99, answers every question, and checks the approval step became an approval, not a question.
   - Result: **21/21 caught**.
6. **Live run (Gemini Flash), all 6 live tests passed, after one real bug:**
   - The AI planner named the package *"480 V switchgear"*. Quotations were matched by the **whole phrase**, so *"Main LV Switchgear"* was never found and no bids were compared. The new trust layer **asked instead of pretending**, which is how we noticed. *Fix:* match any meaningful word (every bid is still checked against the spec), with an offline regression test written first (red, then green).
   - The live goal job then asked **3 questions**, each with a real reason (28%: the AI cited 2 sources that do not exist; 48%: 480 V vs 415 V; 56%: no offer fits the spec and the budget). It ordered nothing.
7. **Final gate:** 179 passed, coverage 88.16%, AmberBench still 100% / 0 fabricated.

### Problems and fixes
1. **The clock-import script put `from app import clock` inside a multi-line import** (a syntax error). *Fix:* insert it before the first `from app` line. *Lesson:* check that the app imports after any scripted edit.
2. **Settings are `PUT /api/settings/{section}` and invalid values give 422.** My test had guessed PATCH and 400. *Fix:* the test now uses the real API.
3. **A malformed shell command** (two heredocs chained, and a `python` that turned out to be the Windows Store stub) hung. *Fix:* stopped it, confirmed nothing was half-applied, and ran the script from a file with the project's own Python.

### Key concepts
| Concept | One-line explanation |
|---|---|
| Computed vs declared confidence | A number derived from facts can be checked and explained; a typed-in number can't. |
| Multiplicative penalties | Each reason scales the score; the score never goes below 0, and the reasons are easy to read. |
| Count each fact once | If two signals describe the same fact, the score drops twice for one problem. |
| Calibration | "90% sure" should be right about 9 times in 10. Checked by grouping answers by confidence and measuring accuracy. |
| Brier score | The mean of (confidence − outcome)². 0 is perfect; 0.25 is "always say 50%". It rewards being sure *only* when right. |
| Human-in-the-loop handoff | Stop, keep the work, ask one clear question, then resume exactly there. |
| Injectable clock | Time is a dependency. One function owns "today", so tests and the simulator can move it. |
| Static (AST) tests | Read the code itself to forbid a pattern (no `date.today()`, no `confidence=0.85`), so the bug can't quietly return. |

### How to test it yourself (from `D:\project\AmberComputer`)
- `.\run-tests.cmd` → expect `179 passed, 6 deselected`.
- `.\run-tests.cmd -k trust -v` → only the Phase 5 tests.
- `cd backend` then `.venv\Scripts\python -m eval.calibration` → the calibration table above.
- **In the app:**
  1. New Job → *"Get the 480 V switchgear package ordered by 2027-03-15 within budget USD 400,000"*.
  2. The job stops at *Prepare a purchase recommendation* with **"Amber is only 52% sure…"** and the reasons.
  3. Answer *"The specification is right: 415 V"* → Continue. The job goes on to the PO approval, and your answer is in the report.
  4. Open any step → **"Why Amber is N% sure"**.
  5. Settings → Execution → *"Ask me when Amber is less sure than"* 0.99 → every job asks at its first step.
  6. Records → note a submittal's days overdue → Job Journey → advance 3 days → it is exactly 3 more.

### Next
Phase 6: multi-day realism. A scheduler that wakes waiting jobs by itself, seeded surprise events (contradictory replies, price changes, an approver on leave), P50/P80 delay forecasts, and restart-anywhere tests with zero duplicate actions.

## 2026-12-07 — Phase 6: a world that moves by itself, surprises, and ranges ✅

**The problems we fixed (audit R10 and "the demo only survives the script"):**
- **Time moved only when someone pressed "3 days pass".** A long-running job that needs a button to wake up is not really long-running.
- **The simulated world was polite.** Vendors answered every question clearly, from the right address, at the quoted price. Real projects are not like that.
- **Delays were single dates.** "The busway arrives on the 19th" hides how unsure that is.

### What we built
| File | What it does | Connects to |
|---|---|---|
| `backend/app/simulation/scheduler.py` | `tick(db, now)`: one simulated day per *N* real seconds (Settings → Simulation; 0 = off). It wakes due replies and timeouts, continues waiting jobs, and **heals** jobs waiting for something that no longer exists. A background thread calls it every few seconds. `now` is an argument, so tests use a frozen clock. | `main.py` (starts and stops the thread), `simulation/service.py` |
| `backend/app/simulation/events.py` | **Seeded surprises.** Per vendor, a *twist*: partial, contradictory, wrong sender, silent or none. Per day, *world events*: price change, approver leave, tool outage. `random.Random(f"{seed}|…")`, so the same seed always gives the same world. | `service.advance()`, `GET /api/simulation/preview/{seed}` |
| `backend/app/simulation/service.py` | Vendors now *write* their twist into the email text. Time moves **one day at a time**, so each day's events happen on their day. `price_change()` revises a quotation after the quote. | the reply reader (Phase 3) reads the result |
| `backend/app/services/approvers.py` + `ApproverAbsence` | The PM on leave → approvals go to the delegate (Sam Patel), with the reason, logged and shown on the card. | `request_approval()` |
| `backend/app/agents/specialists/procurement.py` | Before ordering: **is the price still the one you approved?** If not, the approval is *superseded*, the recommendation is marked *out of date*, and a new revision (`key:r2`) waits for you. Over budget → nothing is drafted. | idempotency keys |
| `backend/app/forecast.py` + `VendorDeliveryHistory` | **P50/P80** from a Monte Carlo over the vendor's own past slips (the *reference class*), smoothed a little (Silverman's rule), with the reasons ("3 of 8 past deliveries were late…"). No history → a wide range that *says* so. The demo history is synthetic and labelled `is_synthetic`. | procurement, schedule and risk specialists |
| `backend/eval/forecast_backtest.py` | Does the P80 really hold 80% of the time? 300 synthetic vendors: forecast the 9th delivery from the first 8. | `python -m eval.forecast_backtest` |
| `backend/eval/chaos.py` | **Chaos run.** A seeded world, the 3 demo jobs plus a goal job, a "person" who approves and answers everything, and optionally a **crash** right after a random external action (then `worker.recover()`, as on startup). It counts duplicate actions, stuck jobs and the **surprises that really happened**. | T6-03/04, `--seeds 50 --crash` |
| Frontend | Demo controls: *Surprises from the world* (price +4%, PM on leave, mailbox outage). Settings: *Simulation (demo)* (seconds per day, chaos seed). Approval card: *For Sam Patel (…on leave…)* and the *Out of date (replaced)* status. | — |
| `backend/tests/test_world.py` | 26 tests, T6-01…T6-08 | — |

### The idea in one picture
```
every few seconds:  a day passes? ─► that day's seeded events (price change, leave, outage)
                                  ─► replies due today (with the vendor's twist) / timeouts
                                  ─► waiting jobs continue; jobs stuck on something already decided are healed
before ordering:    price now == price you approved?  no ─► supersede, mark out of date, ask again (or stop: over budget)
forecasts:          vendor's past slips ─► 4,000 draws ─► P50 "likely", P80 "plan with this"
```

### How we followed Build → Test → Rebuild
1. **Tests first:** 20 tests, red because the modules did not exist.
2. **Chaos found a real bug on its first run.** Seeds 2, 3 and 5 failed at *Track vendor replies* with *"citation not supported by the source"*.
   - **Cause:** when a vendor wrote **two sentences about the same item** (the *contradictory* twist puts them on separate lines), the reply reader joined them into **one quote**. That joined text does not appear anywhere in the email, so the verifier rightly refused it, on every retry, and the job ended failed.
   - **Fix:** keep each sentence (`quotes`) and cite each one separately. The joined text is only for people to read. Regression test written from the exact email chaos produced.
   - *Lesson:* the verifier was right, and the bug was upstream. A strict check plus random inputs finds bugs that hand-written cases miss.
3. **Forecast rounding bias.** The first backtest said P80 held 83–86% of the time (too wide). Rounding the day **up** counted every tie as "on time". *Fix:* whole days, rounded down → 84% on 300 vendors, 82% on 1,000.
4. **The crash never hit a purchase order.** The crash point was drawn from the first 1–3 external actions, which are always emails. *Fix:* 1–5 (every seed does ≥ 5) → 12 of 50 crashes now land right after `issue_purchase_order`. Still no second PO.
5. **Mutation check: 22 deliberate bugs, 15 caught at first.** The 5 survivors were the most useful result of the phase:
   - **M4 (world events off) and M6 (twists off) survived the chaos tests.** The chaos tests checked *safety* but not that anything surprising *happened*. A calm world passed too. Seed 2 had **no world events at all**, and most runs finish in 3–5 days, before many events are due. *Fix:* `run_seed` reports the surprises that really happened, and each chaos test requires at least one. Targeted tests check that seed 6's day-2 events happen and that each twist changes what the vendor writes.
   - **M3 (no wake on a tick without a new day):** a reply that fell due while the process was down. New test.
   - **M18 (stuck jobs never healed):** an approval saved, then a crash before the job continued. New test.
   - **M17 (P80 impact computed from the promised dates):** the test said `p80 ≥ p50`, and *equal* passed. Now strictly later (demo: 4 days likely, 38 at P80).
   - **A mistake of mine in the re-run:** my first "partial twist" test **failed without the mutant too**, so "caught" meant nothing. A mutant only counts as caught if the test is green without it. *Fix:* a direct unit test of `_twist()`.
   - Result: **22/22 caught** in one clean run.
6. **50 seeds, with a crash each:** 50/50 safe (no duplicate, nothing stuck). Surprises across the runs: silent vendor 27 runs, tool outage 26, contradictory 25, price change 19, wrong sender 16, partial 15, PM on leave 15.
7. **Real server:** scheduler off → the day does not move. At 1 s/day → 4 days in 4.5 s with nobody pressing anything, and seed 6's price change and outage happened.
8. **Final gate:** 206 passed, coverage 88.94%. AmberBench still 100% / 0 fabricated; the live tests all pass.

### Problems and fixes
1. **Shell edits and `\n`.** A Python-in-heredoc edit turned `\n` into a real newline (the memory note from Phase 5, again). *Fix:* the Edit tool.
2. **A Node edit script matched nothing** because the frontend files use Windows line endings (CRLF). It stopped before writing anything, by design. *Fix:* the Edit tool.

### Key concepts
| Concept | One-line explanation |
|---|---|
| Scheduler with an injected clock | `tick(db, now)`: the thread passes the real time, and tests pass a frozen one and step it. |
| Seeded randomness | `random.Random("seed|vendor")` gives the same surprises every time, so a failure can be replayed exactly. |
| Chaos testing | Random but replayable inputs plus *invariants* that must always hold (no duplicate action, nothing stuck). |
| Crash-consistency | Kill the process right after an action is committed; the restart must notice it was done and not do it again. |
| Superseding an approval | An approval is for *what you saw*. If the facts change (the price), the old "yes" no longer applies. |
| Monte Carlo / reference class | Forecast from how similar past deliveries really went, not from one guess; read P50/P80 off many simulated futures. |
| Backtest | Check a forecast method on cases where you know the answer: does the P80 hold ~80% of the time? |
| Mutation testing, done right | A mutant is "caught" only if the test passes without it *and* fails with it. |

### How to test it yourself (from `D:\project\AmberComputer`)
- `.\run-tests.cmd` → expect `206 passed, 6 deselected`.
- `.\run-tests.cmd -k world -v` → only the Phase 6 tests.
- `cd backend`, then:
  - `.venv\Scripts\python -m eval.forecast_backtest` → P50 ≈ 54%, P80 ≈ 84%.
  - `.venv\Scripts\python -m eval.chaos --seeds 50 --crash` → takes a few minutes, ends with `50/50 seeds safe`.
- **In the app:**
  1. Settings → *Simulation (demo)* → 10 seconds per day → watch *Simulated day* on the Job Journey count up by itself.
  2. Goal job (*"Get the 415 V switchgear package ordered by … within budget USD 420,000"*) → when the PO waits for you, Job Journey → *Vendor raises price 4%* → approve the old PO → it becomes *Out of date (replaced)* and a new PO at the new price waits for you.
  3. *PM on leave 3 days* → pending approvals now say *For Sam Patel (…)*.
  4. A schedule job → each late delivery shows a P50 and a P80 date with the reasons.

### Next
Phase 7: evaluation, docs, demo and pitch package (AmberBench pass^k, README rewrite, demo script, frontend tests).

## 2026-12-07 — Phase 7: measure it, package it, prove a stranger can run it ✅

**The problems we fixed (audit R11, R12):**
- **Nothing was measured.** "It works" was a claim. Judges trust numbers they can rerun.
- **Nothing proved a stranger could install it.** It worked on *this* PC, which already had everything installed.
- **No submission package:** no pitch, no demo script, no requirement → test map, and no frontend tests.

### What we built
| File | What it does | Connects to |
|---|---|---|
| `backend/eval/run.py` | **AmberBench.** 14 jobs (familiar, multi-day, safety, unseen). Each runs in a throwaway database, with a scripted "person" who approves and answers, for up to 8 simulated days. It is **graded by the final database state**: emails really sent, POs really placed, records really changed, and every cited quote re-read from its source. It reports pass^1/pass^3, value+citation, seconds, tokens, cost and a **MAST label** for every failure. | the whole app; `--live` uses your model |
| `backend/app/ai/providers.py` → `usage_from`, `UsageMeter` | Reads the token counts each provider reports (Gemini includes billed *thinking* tokens) and the model that **really** answered (`modelVersion`), for every call. | AmberBench cost and time |
| `backend/eval/prices.json` | USD per million tokens, with the source page and the date checked. Unknown model → cost "unknown", never guessed. | `_cost()` |
| `backend/tests/test_bench.py` | 18 tests: pass^k maths, metering, each grader rule (both directions), the bugs AmberBench found, data safety, T7-01 offline, T7-02 live. | — |
| `setup.cmd` + `backend/constraints.txt` | **One command** after cloning: venv, exact package versions, `.env`, npm. | README quick start |
| `scripts/clean_clone_check.py` | **T7-03.** Copies exactly what git would give a stranger into an empty folder, then runs setup → tests → server → `/api/health`. | — |
| `frontend/src/**/*.test.ts` (Vitest), `frontend/e2e/demo.e2e.ts` (Playwright) | **F-01:** 13 unit tests (formatting, API errors, inline Markdown). **F-02:** 2 browser tests on their own servers and data: a full multi-day job to the final report, and the switchgear citation. | `npm test`, `npx playwright test` |
| `README.md`, `docs/PITCH.md`, `docs/DEMO_SCRIPT.md`, `docs/ACCEPTANCE.md` | README rewrite (one command, mermaid diagram, models, measured numbers, data provenance, team block), a 10-slide pitch, a 5-minute demo script, and Kaya's requirements mapped to tests. | — |

### The idea in one picture
```
AmberBench, per job:   fresh throwaway DB ─► job ─► scripted person approves/answers ─► days pass ─► done?
                        grade the FINAL STATE: right emails/POs/records? no duplicates? nobody outside the project?
                                               every cited quote really in its source? the right answer, and cited?
                        k tries ─► pass^k = mean over jobs of C(c,k)/C(n,k)     (c = passes out of n tries)
                        every miss ─► a MAST label by fixed rules (FM-1.x spec, FM-2.x agents, FM-3.x verification)
```

### How we followed Build → Test → Rebuild
1. **Tests first:** the grader, pass^k and the meter were tested before the benchmark existed.
2. **AmberBench's first runs found bugs in Amber:**
   - **Nothing overdue to chase → the job FAILED** (a result without its contract's `replies` field). Now it completes and says "nothing to do".
   - **The AI planner turned "415 V switchgear" into "vswitchgear"**, so no bids were found. `clean_package()` now keeps whole words.
   - **"Email Voltline about PO-1004" emailed every late vendor.** The request's scope (a named vendor, or a PO/submittal number) is now honoured.
   - **The AI named the requirement "Rated operational voltage"; the bid just said "415 V".** With one voltage asked and one offered, they are the same thing (rule 3b).
   - **"No offer fits" was said when no offers had been compared at all.** Now it says what really happened.
3. **The live k=3 run found three more problems:**
   - **goal_order_415 failed 3/3 live but passed offline.**
     - *Inspect:* I ran the AI spec reader several times on the same spec. Sometimes it found 11 requirements, sometimes 13: it also split out **"3 phases"** (from "415 V, 3-phase, 50 Hz") and the **"1 s"** withstand time.
     - Our sample Voltline bid **never said 3-phase**, so Amber rightly called it "not stated" and ordered nothing.
     - *The bug was in our data, not in Amber:* a real compliant bid states its phases. We fixed the bid.
     - Then a real gap in Amber appeared: even with "3-phase" in the bid, the reader found nothing. It only knew "label then number" ("COP 6.3"). Counts are written **number first** ("3-phase", "4-pole"). We added that form generically.
   - **slipped_deliveries passed 1/3.** In 2 of 3 tries the model planned only the delivery review, which lists **all** delays and never applies "more than 10 days". A better prompt would still be a coin-flip. *Fix:* a rule in code. If the question has a numeric condition that no chosen skill can apply, the planner adds the Analyst.
   - **The benchmark reset a REAL data folder.**
     - Two runs at once collided on a file in `backend/data/uploads`, which a throwaway run should never touch.
     - *Cause:* the CLI imported `app.config` (to read your API keys) **before** setting `AMBER_DATA_DIR`. `DATA_DIR` is fixed at import time, so only the database moved to the temp folder, while every reset deleted the real uploads.
     - *Damage check:* the real database held only the 10 sample documents, all regenerated, so none of your data was lost.
     - *Fix:* choose the folder first. A guard (`must_be_throwaway`) refuses to run otherwise. A test runs the real command line and checks that `backend/data` is unchanged.
4. **The grader was too narrow at first.** "Which vendor has the most open PO value?" was answered with Northbeam's PO, not the vendor id. The grader now **follows references** (PO → vendor, bid document → quotation) but still requires **exactly** the right answer. Before widening it, I checked what Amber had actually answered, and I tested both directions.
5. **T7-03 clean clone failed twice, for the same reason: Windows Smart App Control** blocked a compiled file (`.pyd`) that a fresh install downloaded.
   - First it was SQLAlchemy's optional speed-ups. It runs the same without them, so `setup.cmd` removes them.
   - Then it was `hypothesis` 6.170.32, released days earlier. My working `.venv` had 6.170.29, whose DLL Windows already trusts.
   - *Real fix:* `backend/constraints.txt` pins every package to versions proven to work here. A `>=` in requirements means "whatever is newest today", which is not reproducible.
   - After the fix: **T7-03 passed** (setup 52 s, 218 tests, `/api/health` 200).
6. **Playwright found a real UI bug:** the report showed `Spec_26-23-00_LV_Switchgear.pdf` as "Spec" + an italic "26-23-00" + "LV_Switchgear.pdf", because the Markdown renderer treated `_..._` inside a word as emphasis. It broke the very citation the demo shows. *Fix:* the CommonMark rule (an underscore inside a word is not emphasis).
7. **Mutation check: 17 planted bugs (grader rules, metering, today's fixes); 13 caught at first.**
   - Survivors:
     - duplicate tool calls not counted;
     - made-up citations not counted;
     - unfinished jobs able to pass;
     - the served model not recorded.
   - New tests cover them, each with a positive control (a real quote counts 0; the same job *finished* passes).
   - My first "unfinished job" test failed for the wrong reason (the job also failed its own check), so it did not isolate the rule. Using "chase 30+ days overdue" (where doing nothing is right *if the job finished*) fixed that.
   - **17/17 caught.**
8. **Final gate:**
   - Backend: 223 passed, coverage 89.25%.
   - Frontend: Vitest 13/13, Playwright 2/2, and the build succeeds.
   - T7-03 passed on the final code.
   - **Live AmberBench k=3 after the fixes: 42/42 tries, pass^1 = pass^3 = 100%**, 0 made-up citations (20 caught), 0 safety violations, $0.0038 per job.
   - *An honest detail:* the median time doubled (6 s → 13 s) with the **same** calls and tokens. Gemini was answering "busy" (503), and Amber's automatic retry waits are inside the measured time. One job took 71 s once and about 20 s the other two times. We report both numbers rather than the flattering one.

### Problems and fixes
1. **`git stash` on one file set aside all of its uncommitted changes** (seven phases' worth), not only my one line. The pop restored them, and I checked. *Lesson:* with uncommitted work, prove "fails without the fix" by editing the line back, not with stash.
2. **The first test-collection error looked like a missing package** (`dotenv`). It wasn't: `pydantic-settings` installs it. Reading the **full** error ("Application Control policy has blocked this file") gave the real cause. *Lesson:* don't guess from the last 4 lines.
3. **Gemini returned HTTP 503 ("high demand")** in one probe. This is temporary and on Google's side; Amber retries and falls back to its rules.

### Key concepts
| Concept | One-line explanation |
|---|---|
| Final-state grading (τ-bench) | Judge what the agent **did** to the world (DB rows), not how its answer sounds. |
| pass^k | The chance **all k** tries succeed: reliability, not luck. Unbiased estimate: C(c,k)/C(n,k). |
| MAST failure labels | A shared vocabulary for why multi-agent systems fail (spec, inter-agent, verification). |
| Value + citation | A fact only counts if it is right **and** points to where it came from. |
| Token metering | Cost = tokens × price; count what the provider **reports**, including thinking tokens. |
| Lock / constraints file | Exact versions, so every install is the same as the one you tested. |
| Clean-clone check | The only real proof that "it works on my machine" also works on theirs. |
| Import-time configuration | A value computed when a module is imported does not change if you set the environment later. |
| Fixing data vs fixing code | When the benchmark disagrees, check which one is wrong: here, first the data, then the code. |

### How to test it yourself (from `D:\project\AmberComputer`)
- `.\run-tests.cmd` → expect `223 passed, 7 deselected`.
- `cd backend`, then `.venv\Scripts\python -m eval.run --k 3` → the offline table (10/14, 0 violations, 0 made-up citations).
- With a key in `backend\.env`: `.venv\Scripts\python -m eval.run --live --k 3` (about 15 minutes on a free tier).
- `cd frontend`, `npm test` → 13 passed; `npx playwright install chromium` (once), then `npx playwright test` → 2 passed.
- `py scripts\clean_clone_check.py` → ends with `T7-03 PASSED` (several minutes).

### Next
All roadmap phases are done. Before submitting: fill in the team and division blocks (README, pitch), record the video with `docs/DEMO_SCRIPT.md`, and commit on a branch.
