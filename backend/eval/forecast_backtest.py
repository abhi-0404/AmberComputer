"""Forecast backtest: does P80 really hold about 80% of the time?

For each of N synthetic vendors (a stated WORLD MODEL, the same family as the demo history):
  - the vendor has a typical slip, a spread, and a chance of a big slip (mill delay, strike...);
  - Amber sees its first 8 deliveries and forecasts the 9th (app/forecast.py);
  - we check whether the 9th really arrived by P50 and by P80.
A calibrated forecast covers ~50% at P50 and ~80% at P80. Too high = ranges too wide (padding);
too low = overconfident. Honest caveat: real calibration needs real delivery records.

Run it:  backend> .venv\\Scripts\\python -m eval.forecast_backtest
"""
import random
from datetime import date

from app.forecast import forecast

HISTORY = 8


def _vendor(r: random.Random):
    typical, spread, big = r.uniform(2, 12), r.uniform(1, 7), r.uniform(0, 0.2)

    def slip() -> int:
        return round(r.gauss(typical, spread)) + (r.randint(10, 30) if r.random() < big else 0)
    return slip


def run(seed: int = 3, vendors: int = 300) -> dict:
    r = random.Random(seed)
    hit50 = hit80 = 0
    for i in range(vendors):
        slip = _vendor(r)
        past = [slip() for _ in range(HISTORY)]
        actual = max(0, slip())  # early counts as on time, as in the forecast
        f = forecast(date(2027, 1, 1), past, seed=i)
        hit50 += actual <= f["p50_slip_days"]
        hit80 += actual <= f["p80_slip_days"]
    p50, p80 = hit50 / vendors, hit80 / vendors
    table = (f"{vendors} vendors, {HISTORY} past deliveries each\n"
             f"P50 covered {p50:.0%} (target 50%)\nP80 covered {p80:.0%} (target 80%)")
    return {"vendors": vendors, "p50_coverage": round(p50, 3), "p80_coverage": round(p80, 3), "table": table}


if __name__ == "__main__":
    print(run()["table"])
