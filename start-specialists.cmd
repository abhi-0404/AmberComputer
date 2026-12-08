@echo off
rem Starts Amber's SEPARATE specialist service (Lead-Time Estimator + Delivery History Analyst).
rem Optional: without it, Amber runs these specialists in-process through the same contract check.
rem To make Amber use this service, put this line in backend\.env and restart the backend:
rem     SPECIALIST_SERVICE_URL=http://127.0.0.1:8765
cd /d "%~dp0backend"
if not exist ".venv\Scripts\python.exe" (
  echo [Amber] x Run start-backend.cmd once first - it sets up the Python environment.
  exit /b 1
)
echo [Amber] Starting the specialist service on http://127.0.0.1:8765  (press Ctrl+C to stop)
".venv\Scripts\python.exe" -m app.remote.server --port 8765
