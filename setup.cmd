@echo off
rem ONE command after cloning: Python environment + packages, backend\.env, frontend packages.
rem Safe to run again. Then: start-backend.cmd and start-frontend.cmd (two terminals). Tests: run-tests.cmd
cd /d "%~dp0"

rem --- Python 3.12+: prefer the "py" launcher (only exists with a real install, never the Microsoft Store stub)
set "PY="
where py >nul 2>nul && py -3 -c "import sys; sys.exit(sys.version_info < (3, 12))" >nul 2>nul && set "PY=py -3"
if not defined PY python -c "import sys; sys.exit(sys.version_info < (3, 12))" >nul 2>nul && set "PY=python"
if not defined PY (
  echo [Amber] x Python 3.12 or newer was not found. Install it from python.org and tick "Add to PATH".
  exit /b 1
)
where node >nul 2>nul || (
  echo [Amber] x Node.js was not found. Install Node.js 20+ from nodejs.org, then open a NEW terminal.
  exit /b 1
)

echo [Amber] 1/3 Python environment and packages (backend\.venv)...
cd backend
if not exist ".venv\Scripts\python.exe" (
  %PY% -m venv .venv || (echo [Amber] x Could not create backend\.venv & exit /b 1)
)
".venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r requirements.txt -r requirements-dev.txt -c constraints.txt || (
  echo [Amber] x Installing Python packages failed. Check your internet connection and try again.
  exit /b 1
)
rem Windows Smart App Control blocks SQLAlchemy's optional compiled speed-ups (*.pyd) in a fresh install
rem ("DLL load failed ... Application Control policy"). SQLAlchemy runs fine without them (pure Python).
del /q /s ".venv\Lib\site-packages\sqlalchemy\*.pyd" >nul 2>nul
if not exist ".env" (
  copy ".env.example" ".env" >nul
  echo [Amber]     created backend\.env - add an AI key there if you have one; without it Amber uses its rules
)

echo [Amber] 2/3 Frontend packages...
cd ..\frontend
call npm install --no-fund --no-audit --loglevel=error || (
  echo [Amber] x npm install failed. Check your internet connection and try again.
  exit /b 1
)

echo [Amber] 3/3 Done.
echo [Amber]   Start:  start-backend.cmd   and, in a second terminal,   start-frontend.cmd
echo [Amber]   Open:   http://localhost:5173
echo [Amber]   Tests:  run-tests.cmd   (browser tests: cd frontend, npx playwright install chromium, npx playwright test)
