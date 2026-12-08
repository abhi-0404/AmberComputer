"""The scheduler: simulated time runs by itself, and waiting jobs wake up when their time comes.

Before Phase 6 nothing happened until someone pressed "3 days pass". Now a background thread calls
tick() every few seconds:

  1. time:  one simulated day passes every `seconds_per_day` real seconds (Settings -> Simulation;
            0 = off, time moves only with the button). Each day brings its seeded world events.
  2. wake:  replies and timeouts that are due happen; jobs waiting for them continue.
  3. heal:  a job waiting for something that no longer exists (e.g. an approval decided just before
            a crash) is continued instead of waiting forever.

tick(db, now) takes the time as an argument, so tests can use a frozen clock and step it by hand.
The "days pass" button still works: it is an accelerator, not the only way time moves.
"""
import logging
import threading
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.models import AppSetting
from app.services.journal import log_activity
from app.services.settings import get_section
from app.simulation import service

log = logging.getLogger("amber.scheduler")
STATE = "scheduler_state"  # app_settings row: {"anchor": ISO time the current simulated day began}
MAX_CATCH_UP_DAYS = 14     # after a long pause (laptop asleep) do not replay a month at once


def _state(db: Session) -> AppSetting:
    row = db.get(AppSetting, STATE)
    if row is None:
        row = AppSetting(key=STATE, value={})
        db.add(row)
    return row


def tick(db: Session, now: datetime) -> dict:
    spd = float(get_section(db, "simulation")["seconds_per_day"] or 0)
    row = _state(db)
    advanced, happened, due = 0, [], []
    if spd <= 0:
        row.value = {}  # off: restart the count when it is switched on again
    elif not row.value.get("anchor"):
        row.value = {"anchor": now.isoformat()}
    else:
        anchor = datetime.fromisoformat(row.value["anchor"])
        advanced = int((now - anchor).total_seconds() // spd)
        if advanced > 0:
            anchor = anchor + timedelta(seconds=advanced * spd)
            if advanced > MAX_CATCH_UP_DAYS:
                advanced, anchor = MAX_CATCH_UP_DAYS, now
            row.value = {"anchor": anchor.isoformat()}
            happened, due = service.advance(db, advanced)
            log_activity(db, job_id=None, action=f"Scheduler: {advanced} simulated day(s) passed", category="system",
                         status="info", output_summary=" | ".join(happened)[:2000], is_simulated=True)
    if not advanced:
        happened, due = service.wake_due(db)
    db.commit()
    resumed = service.continue_jobs(db, due)  # also heals stuck jobs
    return {"advanced_days": advanced, "happened": happened, "resumed_jobs": resumed}


class SchedulerThread:
    """Calls tick() every `interval` seconds until stopped. One failing tick never stops the next."""

    def __init__(self) -> None:
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self, interval: float) -> None:
        if interval <= 0 or (self._thread and self._thread.is_alive()):
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, args=(interval,), name="amber-scheduler", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self, interval: float) -> None:
        from app.database import SessionLocal
        from app.models.common import utcnow

        while not self._stop.wait(interval):
            try:
                with SessionLocal() as db:
                    tick(db, utcnow())
            except Exception:  # noqa: BLE001 - log it and try again next tick
                log.exception("Scheduler tick failed")


scheduler = SchedulerThread()
