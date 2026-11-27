@echo off
rem Runs the automated test suite (uses a temporary database - your demo data is not touched).
cd /d "%~dp0backend"
".venv\Scripts\python.exe" -m pytest -v %*
