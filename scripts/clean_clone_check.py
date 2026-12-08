"""T7-03: does Amber work for a stranger? Copies exactly what git would hand them (tracked + new files, minus
everything .gitignore excludes - so no .venv, no node_modules, no .env, no database) into an EMPTY folder, then:
  setup.cmd  ->  run-tests.cmd  ->  start the backend  ->  GET /api/health must answer 200.

Run from the project folder with any Python 3.12+:   py scripts\\clean_clone_check.py
It takes several minutes (it installs everything from scratch). The copy is deleted at the end.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PORT = 8011


def step(name: str, cmd: list[str] | str, cwd: Path, timeout: int = 1800) -> None:
    print(f"\n=== {name}", flush=True)
    started = time.monotonic()
    r = subprocess.run(cmd, cwd=cwd, shell=isinstance(cmd, str), timeout=timeout, text=True,
                       capture_output=True, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    tail = (r.stdout + r.stderr).strip().splitlines()[-4:]
    print("\n".join(tail))
    print(f"--- {'OK' if r.returncode == 0 else 'FAILED'} in {time.monotonic() - started:.0f} s", flush=True)
    if r.returncode:
        sys.exit(f"T7-03 FAILED at: {name}")


def main() -> None:
    files = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"], cwd=ROOT,
                           capture_output=True, text=True, check=True).stdout.splitlines()
    dest = Path(tempfile.mkdtemp(prefix="amber-clone-")) / "AmberComputer"
    for f in files:
        if (ROOT / f).is_file():
            (dest / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / f, dest / f)
    leaked = [p for p in ("backend/.venv", "frontend/node_modules", "backend/.env") if (dest / p).exists()]
    print(f"Copied {len(files)} files to {dest} (nothing installed, no .env, no database: {not leaked})")
    try:
        step("setup.cmd", f'"{dest / "setup.cmd"}"', dest)
        step("run-tests.cmd", f'"{dest / "run-tests.cmd"}" -q -p no:logging', dest)
        print("\n=== start the backend and ask /api/health", flush=True)
        py = dest / "backend" / ".venv" / "Scripts" / "python.exe"
        env = {**os.environ, "AMBER_DATA_DIR": str(dest / "backend" / "data"), "SCHEDULER_TICK_SECONDS": "0"}
        srv = subprocess.Popen([str(py), "-m", "uvicorn", "app.main:app", "--port", str(PORT)], cwd=dest / "backend",
                               env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(60):
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/health", timeout=3) as r:
                        print(f"/api/health -> {r.status} {r.read()[:120]!r}")
                        break
                except OSError:
                    time.sleep(1)
            else:
                sys.exit("T7-03 FAILED: the backend did not answer /api/health")
        finally:
            srv.terminate()
            srv.wait(15)
        print("\nT7-03 PASSED: a fresh copy installs, passes its tests and serves /api/health.")
    finally:
        shutil.rmtree(dest.parent, ignore_errors=True)


if __name__ == "__main__":
    main()
