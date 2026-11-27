"""FastAPI entry point.

Run from the backend/ folder:
    uvicorn app.main:app --reload --port 8000
"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import api_router
from app.config import get_settings
from app.database import SessionLocal, init_db
from app.seed import seed_demo_data
from app.workers import worker

log = logging.getLogger("amber")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Runs once when the server starts.
    init_db()
    settings = get_settings()
    if settings.demo_mode:
        with SessionLocal() as db:
            if seed_demo_data(db):
                log.warning("Seeded PROJECT ALPHA demo data.")
    worker.start()
    resumed = worker.recover()  # continue jobs that were running before a restart
    if resumed:
        log.warning("Recovered %s unfinished job(s) after restart.", resumed)
    yield
    worker.stop()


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
