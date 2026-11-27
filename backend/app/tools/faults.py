"""Fault injection (demo mode): make a tool fail on purpose to test safe retries.

`inject("send_email", after=1)` lets 1 call succeed, then fails the next one.
That proves the important property: when Amber retries, the emails that were
already sent are NOT sent again (idempotency keys).

Kept in memory on purpose - it is a testing switch, not project data.
"""
import threading

_lock = threading.Lock()
_pending: dict[str, list[int]] = {}  # tool -> [calls_to_let_through, failures_left]


def inject(tool_name: str, times: int = 1, after: int = 0) -> None:
    with _lock:
        _pending[tool_name] = [after, times]


def take(tool_name: str) -> bool:
    """True if this call should fail (and uses up one injected failure)."""
    with _lock:
        state = _pending.get(tool_name)
        if not state or state[1] <= 0:
            return False
        if state[0] > 0:  # let this call through
            state[0] -= 1
            return False
        state[1] -= 1
        return True


def pending() -> dict[str, dict]:
    with _lock:
        return {k: {"succeed_first": v[0], "failures": v[1]} for k, v in _pending.items() if v[1] > 0}
