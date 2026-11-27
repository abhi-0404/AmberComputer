# Amber Computer

**Your AI Construction Project Engineer.**

Amber Computer takes construction jobs in plain English, such as *"Find all submittals more than seven days overdue and prepare vendor follow-ups"*. It plans the work, coordinates specialist agents, uses tools, asks for approval before irreversible actions, saves progress so it can resume after a restart, and reports the result with evidence.

> ✅ **All 5 phases complete.** All 16 acceptance criteria are met; see [docs/ACCEPTANCE.md](docs/ACCEPTANCE.md). Built step by step with explanations in [docs/LEARNING_LOG.md](docs/LEARNING_LOG.md).

## Tech stack
| Layer | Technology |
|---|---|
| Frontend | React 19, Vite, TypeScript, Tailwind CSS v4, Lucide icons, React Router |
| Backend | Python 3.12+, FastAPI, SQLAlchemy 2, SQLite |
| AI | Gemini / OpenAI / Anthropic behind one interface (httpx) + deterministic **demo mode** fallback |
| Documents | PyMuPDF (PDF), python-docx (Word), openpyxl (Excel), csv, text |

## Project structure
```
AmberComputer/
├── backend/
│   ├── app/
│   │   ├── main.py          # FastAPI entry point (startup: create tables, seed demo)
│   │   ├── config.py        # settings from environment / .env
│   │   ├── database.py      # SQLAlchemy engine, session, Base
│   │   ├── models/          # database tables (projects, jobs, approvals, logs…)
│   │   ├── schemas/         # JSON shapes returned by the API
│   │   ├── agents/          # planner, skills, specialists, verifier, reporter, engine
│   │   ├── tools/           # tool registry + document/spreadsheet/email/schedule/procurement tools
│   │   ├── workers/         # background job worker (queue + restart recovery)
│   │   ├── ai/              # LLM provider abstraction (demo now; real providers in Phase 4)
│   │   ├── services/        # journal (events/logs/checkpoints), approvals, alerts, views
│   │   ├── api/routes/      # HTTP endpoints
│   │   └── seed/            # PROJECT ALPHA demo data
│   ├── data/                # SQLite database (created automatically, git-ignored)
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   └── src/
│       ├── api/             # typed API client
│       ├── components/      # layout, ui, brand
│       ├── context/         # selected project, demo mode
│       ├── pages/           # one file per screen
│       └── lib/             # hooks & formatting helpers
└── docs/LEARNING_LOG.md
```

## Quick start (Windows)
From the project folder (`D:\project\AmberComputer`), in **two separate terminals**:
```powershell
.\start-backend.cmd
```
```powershell
.\start-frontend.cmd
```
Then open http://localhost:5173 and click **Run the 3 demo jobs** on the Overview page.
To wipe and reload the demo data: `.\reset-demo.cmd`. To run the automated tests: `.\run-tests.cmd`.
These scripts find the `backend`/`frontend` folders themselves, so they work no matter where you are.

## Run locally (Windows PowerShell)

**1. Backend**, from the `backend` folder:
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --reload --port 8000 --timeout-graceful-shutdown 3
```
API docs: http://localhost:8000/docs

**2. Frontend**, in a second terminal from the `frontend` folder:
```powershell
npm install
npm run dev
```
App: http://localhost:5173

To reset the demo data (and after the database structure changes), run this from `backend`:
```powershell
.\.venv\Scripts\python.exe -m app.reset_demo
```

## Try the long-running demo
1. **New Job** → first example → **Start Job**.
2. **Approvals** → approve the emails (irreversible actions need an extra confirmation).
3. **Job Journey** → *Demo controls* → **3 days pass** → vendors reply (simulated) and one changes a delivery date.
4. Approve the record update → Amber adds a schedule re-check by itself and finishes with a report.

## How Amber works
```
instruction → Planner (choose skills + dependencies) → steps saved
  for each step: Specialist uses Tools → Verifier re-checks → result + checkpoint saved
                 needs approval? → waits (nothing external happens without it)
→ Final report with evidence
```
In demo mode the planner uses transparent rules and the specialists work on real records from the database. Set `STEP_DELAY_SECONDS=0` in `.env` to run steps at full speed.

## Using a real AI model (optional)
Amber works fully without AI keys (demo mode uses transparent rules). To use a model:
1. Add **one** key to `backend/.env`: `GEMINI_API_KEY=…`, `OPENAI_API_KEY=…` or `ANTHROPIC_API_KEY=…`
2. Restart the backend.
3. Go to **Settings → AI model**, choose the provider (and model), press **Save**, then **Test connection**.

Keys stay on the server: they are never stored in the database or sent to the browser. If a call fails, Amber falls back to its rules and records why.

## Tests
```powershell
.\run-tests.cmd
```
33 tests (one per acceptance criterion plus unit tests) run against a temporary database, so your demo data is never touched. The first time, install the test tool: `backend\.venv\Scripts\python -m pip install -r backend\requirements-dev.txt`.

## Demo data
All PROJECT ALPHA records (5 vendors, 10 submittals, 5 purchase orders, 6 deliveries, 12 schedule activities, 2 switchgear quotations and a mock mailbox) are marked `is_demo` and labelled **Demo data** in the UI. Dates are relative to the day the database is created, so overdue items stay overdue.

## Roadmap
| Phase | Scope | Status |
|---|---|---|
| 1 | Foundation: DB models, demo seed, API, design system, app shell, Dashboard | ✅ |
| 2 | Agent engine: planner, specialists, tools, background worker, live updates; New Job, My Jobs, Job Workspace, Specialists | ✅ |
| 3 | Approvals, idempotency, external events, restart recovery; Job Journey, Approvals, Activity Log | ✅ |
| 4 | Projects & Documents (uploads, PDF/DOCX/XLSX parsing, search), Settings, real LLM providers | ✅ |
| 5 | Acceptance testing (33 automated tests), polish | ✅ |
