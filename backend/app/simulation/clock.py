"""The simulated clock (demo mode). Stored in the database so it survives restarts."""
from sqlalchemy.orm import Session

from app.models import SimulationClock


def get_clock(db: Session) -> SimulationClock:
    clock = db.get(SimulationClock, 1)
    if clock is None:
        clock = SimulationClock(id=1, day=0)
        db.add(clock)
        db.flush()
    return clock


def current_day(db: Session) -> int:
    return get_clock(db).day
