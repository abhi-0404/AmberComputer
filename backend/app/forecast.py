"""Delay forecasts as RANGES (P50 / P80), not single dates.

"The busway arrives on the 19th" hides how sure we are. A range says it honestly:
  P50 = half the plausible futures are on or before this date ("likely")
  P80 = 80% are on or before this date ("plan with this one")

Method (Monte Carlo over the vendor's own track record - the "reference class"):
  1. Draw one of the vendor's past slips (days late vs promised) at random...
  2. ...plus a little random smoothing, because 8 past orders are a small sample and the next
     slip will not be an exact copy of an old one (kernel width grows with the history's spread).
  3. Repeat 4,000 times; read P50 and P80 off the sorted results.
Arriving early is counted as on time (equipment that is early waits on site).
No history -> a wide general range, and the drivers SAY so. A vague promise widens the range.
The demo history is synthetic and labelled so (app/seed/history.py). eval/forecast_backtest.py
checks that P80 really holds about 80% of the time.
"""
import random
import statistics
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

NO_HISTORY = (5.0, 8.0)   # (mean, spread) in days when a vendor has no track record: deliberately wide
VAGUE = (2.0, 5.0)        # extra (shift, spread) when the latest promise is vague ("around the 20th")
SAMPLES = 4000


def forecast(promised: date, slips: list[int], *, vague: bool = False, seed: int = 0) -> dict:
    """P50/P80 delivery dates for something promised on `promised`, given the vendor's past slips."""
    r = random.Random(seed)
    drivers = []
    if slips:
        sd = statistics.pstdev(slips) if len(slips) > 1 else 3.0
        width = max(1.0, 1.06 * sd * len(slips) ** -0.2)  # Silverman's rule for the smoothing width
        late = [s for s in slips if s > 0]
        drivers.append(f"{len(late)} of {len(slips)} past deliveries from this vendor were late "
                       f"(median {statistics.median(slips):+g} days, worst {max(slips):+d}).")
        draws = [r.choice(slips) + r.gauss(0, width) for _ in range(SAMPLES)]
    else:
        drivers.append("No delivery history for this vendor, so Amber used a wide general range.")
        draws = [r.gauss(*NO_HISTORY) for _ in range(SAMPLES)]
    if vague:
        drivers.append("The latest promise is vague, which widens the range.")
        draws = [d + r.gauss(*VAGUE) for d in draws]
    draws = sorted(max(0.0, d) for d in draws)  # early counts as on time
    # whole days, NOT rounded up: rounding up counted every tie as "on time" and made the ranges ~4 points too
    # wide in the backtest (P80 covered 83-84% instead of 80%)
    p50, p80 = int(draws[SAMPLES // 2]), int(draws[int(SAMPLES * 0.8)])
    return {"p50": promised + timedelta(days=p50), "p80": promised + timedelta(days=p80),
            "p50_slip_days": p50, "p80_slip_days": p80, "drivers": drivers, "history_n": len(slips)}


def vendor_slips(db: Session, vendor_id: str | None) -> tuple[list[int], bool]:
    """(past slips, all synthetic?) for one vendor."""
    from app.models import VendorDeliveryHistory

    rows = db.scalars(select(VendorDeliveryHistory).where(VendorDeliveryHistory.vendor_id == vendor_id)).all() \
        if vendor_id else []
    return [r.slip_days for r in rows], bool(rows) and all(r.is_synthetic for r in rows)


def as_json(f: dict, synthetic: bool) -> dict:
    out = {**f, "p50": f["p50"].isoformat(), "p80": f["p80"].isoformat()}
    if synthetic:
        out["drivers"] = [*f["drivers"], "The delivery history is synthetic demo data."]
    return out
