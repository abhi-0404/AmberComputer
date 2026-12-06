@echo off
rem Starts the Amber website from anywhere. Safe to run again at any time.
cd /d "%~dp0frontend"

where node >nul 2>nul || (
  echo [Amber] x Node.js was not found. Install Node.js 20+ from nodejs.org, then open a NEW terminal.
  exit /b 1
)

rem --- First-time setup (or after a fresh clone): install packages ---
if not exist "node_modules\vite" (
  echo [Amber] ~ Installing frontend packages - this happens once...
  call npm install --no-fund --no-audit || (
    echo [Amber] x npm install failed. Check your internet connection and try again.
    exit /b 1
  )
)

rem --- Pre-start checks (port 5173, backend status) ---
node scripts\preflight.mjs || exit /b 1

echo [Amber] Starting the app on http://localhost:5173  (press Ctrl+C to stop)
call npm run dev
