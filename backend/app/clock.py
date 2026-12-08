"""Amber's one clock.

Every business date ("is this submittal overdue?", "when would we order?") must come
from here, so the whole app agrees on what day it is. In demo mode the simulator can
fast-forward time; `today(db)` includes those simulated days. Audit timestamps
("when did this row change?") are a different thing and use `utcnow()` in models/common.py.

A static test (T5-06) fails if anything else asks the real calendar for today's date.
"""
from datetime import date, timedelta

from sqlalchemy.orm import Session


def calendar_today() -> date:
    """The real date on this computer. Only the seed and the clock itself should need it."""
    return date.today()


def days_passed(db: Session) -> int:
    """How many simulated days have passed since the demo started (0 outside the simulator)."""
    from app.simulation.clock import current_day  # local import: avoids a models import cycle
    return current_day(db)


def today(db: Session) -> date:
    """The project's 'today': the calendar date plus any simulated days."""
    return calendar_today() + timedelta(days=days_passed(db))
