@echo off
rem Starts the Amber website from anywhere.
cd /d "%~dp0frontend"
echo [Amber] Starting the app on http://localhost:5173  (press Ctrl+C to stop)
npm run dev
