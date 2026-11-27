@echo off
rem Starts the Amber backend from anywhere.
rem %~dp0 = the folder this script is in (the project root), so paths always work.
cd /d "%~dp0backend"
if not exist ".venv\Scripts\python.exe" (
  echo [Amber] Python environment not found in backend\.venv
  echo [Amber] Create it first:  cd backend  then  python -m venv .venv  and  .venv\Scripts\python -m pip install -r requirements.txt
  exit /b 1
)
echo [Amber] Starting backend on http://localhost:8000  (press Ctrl+C to stop)
".venv\Scripts\python.exe" -m uvicorn app.main:app --reload --port 8000 --timeout-graceful-shutdown 3
