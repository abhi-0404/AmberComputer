"""One job worker per database.

Why: on start-up the worker re-runs every job marked "in progress" (that is how
Amber recovers after a crash). If two processes used the same data - say the
web backend AND a separate stdio MCP server - the second one would "recover"
jobs the first is still running, and both would work on the same job.

How: the first process takes an operating-system lock on a file in the data
folder. A second process can't get it and refuses to start, with a clear
message. If a process crashes, the OS frees the lock by itself, so restart
recovery still works (no stale lock to clean up by hand).
"""
import os
from pathlib import Path
from typing import IO

LOCK_NAME = "worker.lock"


def acquire_worker_lock(data_dir: Path) -> IO | None:
    """Returns an open handle while we hold the lock, or None if another process has it."""
    data_dir.mkdir(parents=True, exist_ok=True)
    fh = open(data_dir / LOCK_NAME, "a+b")  # noqa: SIM115 - must stay open while we hold the lock
    try:
        if os.name == "nt":
            import msvcrt
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)  # lock 1 byte, don't wait
        else:
            import fcntl
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        fh.close()
        return None
    return fh


def release_worker_lock(fh: IO | None) -> None:
    if fh is None or fh.closed:
        return
    try:
        if os.name == "nt":
            import msvcrt
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
    finally:
        fh.close()


def already_running_message(data_dir: Path) -> str:
    return (f"Amber is already running on this data folder ({data_dir}) - most likely the web backend.\n"
            "Only one process may run jobs at a time, so this one will not start.\n"
            "Connect your MCP client to the running backend instead:  http://localhost:8000/mcp\n"
            "(or stop the other process and try again).")
