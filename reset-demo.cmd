@echo off
rem Resets the demo database (deletes all jobs, approvals and logs; reloads PROJECT ALPHA).
rem Safe to run while the backend is running.
cd /d "%~dp0backend"
".venv\Scripts\python.exe" -m app.reset_demo
