"""How Amber calls a remote specialist - the ONLY way it may.

    call("leadtime_history", LeadTimeIn(...))  ->  CallResult(output=LeadTimeOut, transport, attempts, ms)

Two transports, one contract check:
  * "http"   - SPECIALIST_SERVICE_URL is set: a real HTTP call to the separate service.
  * "local"  - no URL: the SAME request handler runs in this process (demo mode needs no second program).
               The request is still turned into JSON and back, so nothing can bypass the contract.

Failure rules (T4-05, T4-06):
  * not reachable / too slow / 502-504  -> retried with a short back-off, then SpecialistUnavailable
  * version mismatch (409)              -> ContractMismatch at once: retrying cannot fix a mismatch
  * any other refusal                   -> SpecialistRefused at once
The caller turns each of these into "a person is needed" - never into a guess.
"""
import json
import time
from dataclasses import dataclass

import httpx
from pydantic import BaseModel, ValidationError

from app.config import get_settings
from app.remote.contracts import REMOTE_CONTRACTS


class RemoteError(Exception):
    def __init__(self, message: str, attempts: int = 1):
        super().__init__(message)
        self.message, self.attempts = message, attempts


class SpecialistUnavailable(RemoteError):
    """Could not get an answer (down, slow, overloaded)."""


class ContractMismatch(RemoteError):
    """The two sides speak different versions of the contract."""


class SpecialistRefused(RemoteError):
    """The service answered, but refused the request (bad input, unknown specialist...)."""


@dataclass
class CallResult:
    output: BaseModel
    transport: str  # "http" | "local"
    attempts: int
    ms: int


_override: dict | None = None


def configure(**settings) -> None:
    """Tests (and the demo) can point the client elsewhere: configure(url=..., timeout=..., attempts=...).
    configure() with no arguments goes back to the values in .env."""
    global _override
    _override = settings or None


_SETTING = {"url": "specialist_service_url", "timeout": "specialist_timeout", "attempts": "specialist_attempts"}


def _setting(name: str):
    if _override is not None and name in _override:
        return _override[name]
    return getattr(get_settings(), _SETTING[name])


def transport() -> str:
    return "http" if _setting("url") else "local"


def call(name: str, inp: BaseModel, *, version: str | None = None) -> CallResult:
    c = REMOTE_CONTRACTS[name]
    payload = {"version": version or c.version, "input": json.loads(inp.model_dump_json())}
    url, started = _setting("url"), time.monotonic()
    if url:
        body, attempts = _over_http(f"{str(url).rstrip('/')}/specialists/{name}", payload)
    else:
        body, attempts = _in_process(name, payload), 1
    try:  # the caller checks the answer against the contract too - it never trusts the other side blindly
        out = c.output_model.model_validate(body["output"])
    except (KeyError, TypeError, ValidationError) as e:
        raise SpecialistRefused(f"{c.title} answered outside its contract {c.label}: {e}", attempts) from None
    return CallResult(out, "http" if url else "local", attempts, round(1000 * (time.monotonic() - started)))


def _in_process(name: str, payload: dict) -> dict:
    from app.remote.server import Refused, handle

    try:
        return handle(name, json.loads(json.dumps(payload)))
    except Refused as r:
        raise (ContractMismatch if r.status == 409 else SpecialistRefused)(r.message) from None


def _over_http(url: str, payload: dict) -> tuple[dict, int]:
    attempts = max(1, int(_setting("attempts")))
    timeout = float(_setting("timeout"))
    last = ""
    for i in range(1, attempts + 1):
        try:
            r = httpx.post(url, json=payload, timeout=timeout)
        except httpx.TimeoutException:
            last = f"no answer within {timeout:g} s"
        except httpx.TransportError as e:
            last = f"could not connect ({type(e).__name__})"
        else:
            if r.status_code == 200:
                return r.json(), i
            message = _message(r)
            if r.status_code == 409:
                raise ContractMismatch(message, i)
            if r.status_code not in (502, 503, 504):
                raise SpecialistRefused(f"HTTP {r.status_code}: {message}", i)
            last = f"HTTP {r.status_code}: {message}"
        if i < attempts:
            time.sleep(0.2 * 2 ** (i - 1))  # 0.2 s, 0.4 s, ... - short, so a job never hangs
    raise SpecialistUnavailable(f"{last} after {attempts} attempt(s)", attempts)


def _message(r: httpx.Response) -> str:
    try:
        return str(r.json().get("message") or r.text)[:300]
    except ValueError:
        return r.text[:300]
