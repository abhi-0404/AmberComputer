"""The specialist service: a separate program hosting the remote specialists.

Run it (from backend/):   .\\.venv\\Scripts\\python -m app.remote.server --port 8765
Then tell Amber where it is, in backend/.env:   SPECIALIST_SERVICE_URL=http://127.0.0.1:8765

Endpoints
  GET  /health                  is it up?
  GET  /contracts               every specialist's contract (name, version, input and output JSON schema)
  POST /specialists/{name}      body {"version": "1.0", "input": {...}}  ->  {"output": {...}, "contract": ...}
  GET  /stats                   how many calls each specialist answered (used by tests and the demo)

Refusals are clear and never a stack trace: 404 unknown specialist, 409 contract version mismatch,
422 input (or, defensively, our own output) does not match the contract.
"""
import asyncio
import os
from collections import Counter

from pydantic import ValidationError

from app.remote.contracts import REMOTE_CONTRACTS
from app.remote.specialists import IMPLEMENTATIONS

CALLS: Counter = Counter()


class Refused(Exception):
    """A request the service will not answer. `status` is the HTTP status to send."""

    def __init__(self, status: int, kind: str, message: str):
        super().__init__(message)
        self.status, self.kind, self.message = status, kind, message


def _errors(e: ValidationError) -> str:
    return "; ".join(f"{'.'.join(str(p) for p in err['loc'])}: {err['msg']}" for err in e.errors()[:5])


def handle(name: str, payload: dict) -> dict:
    """The one code path every call takes - over HTTP or in-process."""
    c = REMOTE_CONTRACTS.get(name)
    if c is None:
        raise Refused(404, "unknown_specialist", f"No specialist '{name}' here. Known: {', '.join(REMOTE_CONTRACTS)}.")
    asked = str((payload or {}).get("version") or "")
    if asked != c.version:
        raise Refused(409, "contract_version_mismatch",
                      f"Contract {c.contract} for '{name}' is version {c.version} here; the caller expects "
                      f"version {asked or '(none)'}. Update one side so both speak the same version.")
    try:
        inp = c.input_model.model_validate((payload or {}).get("input") or {})
    except ValidationError as e:
        raise Refused(422, "invalid_input", f"Input does not match {c.label}: {_errors(e)}") from None
    out = IMPLEMENTATIONS[name](inp)
    try:  # check our own answer too: a service must not break its side of the contract
        out = c.output_model.model_validate(out.model_dump())
    except ValidationError as e:
        raise Refused(500, "invalid_output", f"{name} produced output that breaks {c.label}: {_errors(e)}") from None
    CALLS[name] += 1
    return {"output": out.model_dump(mode="json"), "contract": c.contract, "version": c.version, "specialist": name}


def create_app():
    from fastapi import FastAPI, Request
    from fastapi.responses import JSONResponse

    app = FastAPI(title="Amber specialist service", version="1.0")

    @app.get("/health")
    def health() -> dict:
        return {"ok": True, "specialists": list(REMOTE_CONTRACTS)}

    @app.get("/contracts")
    def contracts() -> dict:
        return {"contracts": [c.describe() for c in REMOTE_CONTRACTS.values()]}

    @app.get("/stats")
    def stats() -> dict:
        return {"calls": dict(CALLS)}

    @app.post("/specialists/{name}")
    async def call(name: str, request: Request):
        delay = float(os.environ.get("AMBER_SPECIALIST_DELAY") or 0)  # tests use it to play a SLOW service
        if delay:
            await asyncio.sleep(delay)  # (time.sleep would freeze the whole server)
        try:
            payload = await request.json()
        except ValueError:
            return JSONResponse({"error": "invalid_json", "message": "Body must be JSON."}, status_code=400)
        try:
            return handle(name, payload)
        except Refused as r:
            return JSONResponse({"error": r.kind, "message": r.message}, status_code=r.status)

    return app


def main() -> None:
    import argparse

    import uvicorn

    p = argparse.ArgumentParser(description="Run Amber's specialist service")
    p.add_argument("--host", default="127.0.0.1", help="Interface to listen on (default: this computer only)")
    p.add_argument("--port", type=int, default=8765)
    a = p.parse_args()
    print(f"Specialist service on http://{a.host}:{a.port}  ({', '.join(REMOTE_CONTRACTS)})", flush=True)
    uvicorn.run(create_app(), host=a.host, port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
