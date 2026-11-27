"""Background worker: runs jobs OFF the web request.

POST /api/jobs returns immediately; the job is put on a queue and this worker
thread picks it up. One thread keeps SQLite writes simple and orderly.

On startup `recover()` re-queues unfinished jobs, which is how Amber continues
after the server restarts.
"""
import logging
import queue
import threading

from sqlalchemy import func, select

from app.agents.engine import run_job
from app.database import SessionLocal
from app.models import ApprovalRequest, ExternalResponse, Job, JobStep
from app.services.journal import add_event, log_activity

log = logging.getLogger("amber.worker")


class JobWorker:
    def __init__(self) -> None:
        self._queue: queue.Queue[str | None] = queue.Queue()
        self._queued: set[str] = set()
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._loop, name="amber-job-worker", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._queue.put(None)

    def submit(self, job_id: str) -> None:
        with self._lock:
            if job_id in self._queued:
                return  # already waiting to run
            self._queued.add(job_id)
        self._queue.put(job_id)

    def _loop(self) -> None:
        while True:
            job_id = self._queue.get()
            if job_id is None:
                return
            with self._lock:
                self._queued.discard(job_id)
            try:
                run_job(job_id)
            except Exception:  # noqa: BLE001 - never let one job kill the worker
                log.exception("Job %s crashed", job_id)
                self._mark_crashed(job_id)

    @staticmethod
    def _mark_crashed(job_id: str) -> None:
        with SessionLocal() as db:
            job = db.get(Job, job_id)
            if job:
                job.status = "failed"
                job.status_message = "Amber hit an unexpected error. Your progress is saved - you can retry."
                add_event(db, job_id, "job_failed", job.status_message)
                db.commit()

    def recover(self) -> int:
        """Re-queue jobs that were running when the server stopped."""
        with SessionLocal() as db:
            jobs = list(db.scalars(select(Job).where(Job.status.in_(("planning", "in_progress")))))
            for job in jobs:
                # A step interrupted mid-way is safe to re-run: completed external
                # actions are protected by idempotency keys.
                for s in db.scalars(select(JobStep).where(JobStep.job_id == job.id, JobStep.status == "in_progress")):
                    s.status = "upcoming"
                add_event(db, job.id, "job_recovered",
                          "Amber restarted and is continuing from your last saved progress.")
                log_activity(db, job_id=job.id, action="Resumed job after application restart", category="system")
            # A job waiting for something that has since been resolved (e.g. approval
            # decided just before a crash) would otherwise wait forever.
            for job in db.scalars(select(Job).where(Job.status.in_(("waiting_approval", "waiting_response")))):
                open_approvals = db.scalar(select(func.count()).select_from(ApprovalRequest).where(
                    ApprovalRequest.job_id == job.id, ApprovalRequest.status == "pending")) or 0
                open_waits = db.scalar(select(func.count()).select_from(ExternalResponse).where(
                    ExternalResponse.job_id == job.id, ExternalResponse.status == "waiting")) or 0
                stuck = (job.status == "waiting_approval" and not open_approvals) or (
                    job.status == "waiting_response" and not open_waits)
                if stuck:
                    job.status = "in_progress"
                    jobs.append(job)
                    add_event(db, job.id, "job_recovered", "Amber restarted and found it can continue this job.")
            db.commit()
            ids = [j.id for j in jobs]
        for jid in ids:
            self.submit(jid)
        return len(ids)


worker = JobWorker()
