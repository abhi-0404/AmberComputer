"""FastAPI entry point.

Run from the backend/ folder:
    uvicorn app.main:app --reload --port 8000
"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import api_router
from app.config import DATA_DIR, get_settings
from app.database import SessionLocal, init_db
from app.mcp_server import server as mcp_server
from app.seed import seed_demo_data
from app.workers import worker
from app.workers.lock import acquire_worker_lock, already_running_message, release_worker_lock

log = logging.getLogger("amber")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Runs once when the server starts.
    # Only ONE process may run jobs on this data (see app/workers/lock.py).
    lock = acquire_worker_lock(DATA_DIR)
    if lock is None:
        raise RuntimeError(already_running_message(DATA_DIR).replace("this one will not start", "the backend "
                           "will not start").replace("most likely the web backend", "probably a stdio MCP server"))
    init_db()
    settings = get_settings()
    if settings.demo_mode:
        with SessionLocal() as db:
            if seed_demo_data(db):
                log.warning("Seeded PROJECT ALPHA demo data.")
            from app.seed.history import ensure_world_data
            ensure_world_data(db)  # an older demo database gains the Phase 6 data
    worker.start()
    if settings.demo_mode:  # Phase 6: simulated time runs by itself and wakes waiting jobs
        from app.simulation.scheduler import scheduler
        scheduler.start(settings.scheduler_tick_seconds)
    resumed = worker.recover()  # continue jobs that were running before a restart
    if resumed:
        log.warning("Recovered %s unfinished job(s) after restart.", resumed)
    try:
        async with mcp_server.session_manager.run():  # serves Amber at http://localhost:8000/mcp
            yield
    finally:
        from app.simulation.scheduler import scheduler
        scheduler.stop()
        worker.stop()
        release_worker_lock(lock)


settings = get_settings()
app = FastAPI(title="Amber Computer API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)


@app.get("/", include_in_schema=False)
def root() -> dict:
    """Friendly answer for anyone who opens the backend address in a browser."""
    return {
        "message": "Amber Computer API is running. This is the backend - open the app at http://localhost:5173",
        "app": "http://localhost:5173",
        "api_docs": "http://localhost:8000/docs",
        "health": "http://localhost:8000/api/health",
    }


# MCP endpoint for Amber (and any MCP client): http://localhost:8000/mcp
# Mounted LAST so every /api route above is matched first.
app.mount("/", mcp_server.streamable_http_app())
