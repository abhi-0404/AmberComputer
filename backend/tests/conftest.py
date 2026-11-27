"""Shared test setup ("fixtures").

IMPORTANT ordering: the environment variables below are set BEFORE the app is
imported, because app/config.py and app/database.py read them at import time.
Result: tests use a throwaway folder + database and never touch backend/data.
"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="amber-tests-"))
os.environ.update({
    "AMBER_DATA_DIR": str(TMP),
    "DATABASE_URL": f"sqlite:///{(TMP / 'test.db').as_posix()}",
    "DEMO_MODE": "true",
    "STEP_DELAY_SECONDS": "0",  # no pauses between steps in tests
    "LLM_PROVIDER": "demo",
    "GEMINI_API_KEY": "", "OPENAI_API_KEY": "", "ANTHROPIC_API_KEY": "",  # never call a real AI in tests
})
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # make `import app` work

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

INSTRUCTIONS = {
    "submittals": "Find all submittals that are more than seven days overdue, identify the responsible vendors, "
                  "prepare follow-up emails, and identify schedule risks.",
    "switchgear": "Review the switchgear procurement package, compare supplier quotations, check the technical "
                  "specifications, identify missing information, and prepare a purchase recommendation.",
    "schedule": "Review the project schedule, identify activities affected by delayed equipment deliveries, "
                "analyse dependencies, and prepare a recovery recommendation.",
}


@pytest.fixture(scope="session")
def _app():
    from app.agents.engine import run_job
    from app.api.routes import jobs
    from app.main import app
    from app.workers import worker

    # Run jobs immediately in the calling thread instead of the background
    # worker, so a test can check the result right after making a request.
    worker.submit = run_job
    jobs.STREAM_SECONDS = 2  # keep SSE tests short
    with TestClient(app) as c:
        yield c
    from app.database import engine
    engine.dispose()  # release the SQLite file so Windows can delete it
    shutil.rmtree(TMP, ignore_errors=True)


@pytest.fixture
def client(_app):
    """A fresh Project Alpha before every test, so tests can't affect each other."""
    from app.reset_demo import main as reset
    from app.tools import faults

    reset()
    faults._pending.clear()
    return _app


# ---------------------------------------------------------------- helpers
def start_job(client, key_or_text: str, **extra) -> dict:
    text = INSTRUCTIONS.get(key_or_text, key_or_text)
    r = client.post("/api/jobs", json={"project_id": "prj_alpha", "instruction": text, **extra})
    assert r.status_code == 201, r.text
    return client.get(f"/api/jobs/{r.json()['id']}").json()


def job(client, job_id: str) -> dict:
    return client.get(f"/api/jobs/{job_id}").json()


def pending_approvals(client, job_id: str) -> list[dict]:
    return [a for a in client.get("/api/approvals?status=pending").json() if a["job_id"] == job_id]


def approve_all(client, job_id: str) -> None:
    for a in pending_approvals(client, job_id):
        r = client.post(f"/api/approvals/{a['id']}/decision",
                        json={"decision": "approve", "confirm_irreversible": a["is_irreversible"]})
        assert r.status_code == 200, r.text
