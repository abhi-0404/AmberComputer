r"""Pre-start check for the backend - run automatically by start-backend.cmd.

It turns the usual start-up failures into plain-language messages, and fixes
what it safely can:

  1. missing packages                  -> installs them from requirements.txt
  2. compiled SQLAlchemy (blockable)   -> swaps in the pure-Python edition
  3. a library blocked by Windows Smart App Control -> retries, then explains
  4. port 8000 already in use          -> says by what, and how to stop it
  5. AI setup                          -> which provider, key present or not (never prints the key)

Exit code 0 = OK to start the server, 1 = stop (the message says why).
Run by hand from backend\:   .venv\Scripts\python.exe -m app.preflight
"""
import json
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
PY = sys.executable
PORT = 8000
BLOCKED = "Application Control policy has blocked"

# import name -> (what it is for, is the app unusable without it?)
MODULES = {
    "fastapi": ("the web API", True),
    "pydantic_core": ("checking data sent to the API", True),
    "sqlalchemy": ("the database", True),
    "uvicorn": ("the web server", True),
    "httpx": ("calling AI providers", False),
    "pypdf": ("reading PDF files", False),
    "openpyxl": ("reading Excel files", False),
    "docx": ("reading Word files", False),
    "email_validator": ("checking email addresses in Settings", False),
}


def say(icon: str, text: str) -> None:
    print(f"[Amber] {icon} {text}", flush=True)


_PROBE = """
import importlib, json, sys
out = {}
for name in sys.argv[1:]:
    try:
        importlib.import_module(name)
        out[name] = None
    except Exception as e:  # a blocked DLL raises ImportError, which we can catch
        out[name] = f"{type(e).__name__}: {e}"
print(json.dumps(out))
"""


def try_imports(modules: list[str]) -> dict[str, str | None]:
    """Import all modules in ONE separate Python (fast), so a blocked DLL can't
    affect this checker. Returns {module: None if OK, else the error text}."""
    r = subprocess.run([PY, "-c", _PROBE, *modules], capture_output=True, text=True, cwd=BACKEND)
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):  # the probe itself crashed - report it for every module
        lines = [ln for ln in (r.stderr or "").splitlines() if ln.strip()]
        return {m: (lines[-1] if lines else "unknown error") for m in modules}


def try_import(module: str) -> str | None:
    return try_imports([module])[module]


def pip(*args: str) -> bool:
    return subprocess.run([PY, "-m", "pip", *args, "-q", "--disable-pip-version-check"], cwd=BACKEND).returncode == 0


# ---------------------------------------------------------------- 1. packages
def ensure_packages() -> None:
    import importlib.util  # find_spec only LOCATES a package - no DLL is loaded, so this is instant and safe
    missing = [m for m in MODULES if importlib.util.find_spec(m) is None]
    if missing:
        say("~", f"Installing missing packages ({', '.join(missing)}) - this happens once...")
        if not pip("install", "-r", "requirements.txt"):
            say("x", "Could not install packages. Check your internet connection and run start-backend.cmd again.")
            sys.exit(1)


# ---------------------------------------------------------------- 2. pure SQLAlchemy
def sqlalchemy_dir() -> Path | None:
    r = subprocess.run([PY, "-c", "import importlib.util as u; s=u.find_spec('sqlalchemy'); "
                                  "print(s.submodule_search_locations[0] if s else '')"], capture_output=True, text=True)
    p = r.stdout.strip()
    return Path(p) if p else None


def ensure_pure_sqlalchemy() -> None:
    """The compiled SQLAlchemy ships DLLs that Smart App Control can block; the
    pure-Python edition (same code, no DLLs) can't be blocked that way."""
    d = sqlalchemy_dir()
    if not d or not any(d.rglob("*.pyd")):
        return
    version = subprocess.run([PY, "-c", "import importlib.metadata as m; print(m.version('sqlalchemy'))"],
                             capture_output=True, text=True).stdout.strip()
    say("~", f"Switching SQLAlchemy {version} to its pure-Python edition (avoids Windows DLL blocks)...")
    with tempfile.TemporaryDirectory() as tmp:
        ok = pip("download", f"sqlalchemy=={version}", "--no-deps", "--only-binary=:all:", "--platform", "any",
                 "--implementation", "py", "--abi", "none",
                 "--python-version", f"{sys.version_info.major}.{sys.version_info.minor}", "-d", tmp)
        wheels = list(Path(tmp).glob("*.whl"))
        if ok and wheels:
            ok = pip("install", "--force-reinstall", "--no-deps", str(wheels[0]))
    say("+" if ok else "!", "SQLAlchemy is now pure Python." if ok else
        "Could not switch SQLAlchemy (no internet?). Continuing with the compiled version.")


# ---------------------------------------------------------------- 3. blocked libraries
def check_imports() -> None:
    problems = []
    results = try_imports(list(MODULES))
    for module, (purpose, critical) in MODULES.items():
        err = results[module]
        for _ in range(2):  # Smart App Control often allows the file after a first check
            if not (err and BLOCKED in err):
                break
            time.sleep(3)
            err = try_import(module)
        if err:
            problems.append((module, purpose, critical, err))

    for module, purpose, critical, err in problems:
        if BLOCKED in err:
            say("x" if critical else "!", f"Windows Smart App Control is blocking '{module}' ({purpose}).")
        else:
            say("x" if critical else "!", f"'{module}' ({purpose}) failed to load: {err}")
    if any(c for _, _, c, _ in problems):
        say("x", "The backend can't start without the item(s) above.")
        if any(BLOCKED in e for *_, e in problems):
            say(" ", "Try again in a minute (Windows often allows the file after checking it). If it keeps")
            say(" ", "happening, tell Claude which library is blocked - it can be switched to a pure-Python one.")
        sys.exit(1)
    if problems:
        say("!", "Starting anyway - only the feature(s) above won't work.")


# ---------------------------------------------------------------- 4. port
def port_owner(port: int) -> str:
    try:
        out = subprocess.run(["netstat", "-ano", "-p", "tcp"], capture_output=True, text=True).stdout
        pid = next(ln.split()[-1] for ln in out.splitlines() if f":{port} " in ln and "LISTENING" in ln)
        name = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"],
                              capture_output=True, text=True).stdout.split(",")[0].strip('"')
        return f"{name} (PID {pid})"
    except (StopIteration, OSError, IndexError):
        return "another program"


def check_port() -> None:
    with socket.socket() as s:
        try:
            s.bind(("127.0.0.1", PORT))
            return  # free
        except OSError:
            pass
    try:  # is it Amber itself?
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/health", timeout=2) as r:
            if json.load(r).get("app") == "Amber Computer":
                say("+", f"Amber's backend is ALREADY running on http://localhost:{PORT} - nothing to do.")
                say(" ", "(To restart it: press Ctrl+C in the terminal where it runs, then start it again.)")
                sys.exit(1)
    except Exception:  # noqa: BLE001 - not Amber, or not a web server at all
        pass
    owner = port_owner(PORT)
    say("x", f"Port {PORT} is already used by {owner} - probably another project's server.")
    pid = owner.split("PID ")[-1].rstrip(")") if "PID" in owner else "<PID>"
    say(" ", f"Stop it in its own terminal (Ctrl+C), or run:  taskkill /PID {pid} /T /F")
    sys.exit(1)


# ---------------------------------------------------------------- 5. AI setup
def report_ai() -> None:
    env, example = BACKEND / ".env", BACKEND / ".env.example"

    def values(p: Path) -> dict[str, str]:
        if not p.exists():
            return {}
        pairs = (ln.split("=", 1) for ln in p.read_text(encoding="utf-8-sig").splitlines() if "=" in ln and not ln.startswith("#"))
        return {k.strip(): v.strip() for k, v in pairs}

    if any(v for k, v in values(example).items() if k.endswith("_API_KEY")):
        say("!", "An API key is written in backend\\.env.example - that file is saved to GitHub!")
        say(" ", "Move the key to backend\\.env (create it by copying .env.example) and clear it in .env.example.")
    e = values(env)
    provider = e.get("LLM_PROVIDER") or "demo"
    if provider == "demo":
        say("i", "AI: demo mode (rule-based planning, no AI calls).")
    elif e.get(f"{provider.upper()}_API_KEY"):
        say("i", f"AI: {provider} ({e.get('LLM_MODEL') or 'default model'}) - key found in backend\\.env.")
    else:
        say("!", f"AI: {provider} is selected but backend\\.env has no {provider.upper()}_API_KEY - Amber will use its rules.")


def main() -> None:
    say("i", f"Checking everything before start-up (Python {sys.version.split()[0]})...")
    ensure_packages()
    ensure_pure_sqlalchemy()
    check_imports()
    check_port()
    report_ai()
    say("+", "All checks passed.")


if __name__ == "__main__":
    main()
