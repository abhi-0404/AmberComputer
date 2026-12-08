"""Seeded surprises (demo mode): a world nobody scripted, that can still be replayed.

With no seed, vendors behave as scripted in scenarios.py. With a seed (Settings -> Simulation ->
chaos seed), each vendor gets a seeded behaviour and each simulated day may bring a world event:

  vendor twists   partial (answers only part), contradictory (two dates), wrong_sender (a different
                  address writes), silent (never replies), none
  world events    price_change (a quoted price rises after the quote), approver_leave (the PM goes
                  on leave; approvals go to the delegate), tool_outage (a tool fails for a while)

Everything is derived from (seed, what, which): the SAME seed always gives the SAME world, so a
failure found with seed 37 can be replayed with seed 37. `preview(seed)` shows a world without
running it.
"""
import random
from dataclasses import asdict

from app.simulation.scenarios import VendorScenario

TWISTS = ("none", "partial", "contradictory", "wrong_sender", "silent")
TWIST_WEIGHTS = (40, 15, 15, 10, 20)
OUTAGE_TOOLS = ("send_email", "read_delivery_records", "list_quotations", "read_submittal_tracker",
                "update_project_record")
VENDORS = ("ven_northbeam", "ven_sentinel", "ven_clearair", "ven_voltline", "ven_meridian")
NOTES = {"partial": "We are still checking some of the items.", "contradictory": "Our logistics team is reviewing.",
         "wrong_sender": "", "silent": "", "none": ""}


def _rng(seed: int, *key) -> random.Random:
    return random.Random("|".join(map(str, (seed, *key))))  # a string seed is stable across runs


def vendor_behaviour(seed: int, vendor_id: str | None) -> VendorScenario:
    r = _rng(seed, "vendor", vendor_id or "")
    twist = r.choices(TWISTS, weights=TWIST_WEIGHTS)[0]
    return VendorScenario(reply_after_days=None if twist == "silent" else r.randint(1, 4),
                          commit_in_days=r.randint(2, 10), delivery_shift_days=r.choice((-5, 0, 0, 3, 7, 12)),
                          note=NOTES[twist], style=r.choice(("firm", "firm_iso", "vague")), twist=twist)


def world_events(seed: int, day: int) -> list[dict]:
    """What happens in the world on simulated `day` (besides vendor replies)."""
    r = _rng(seed, "day", day)
    out = []
    if r.random() < 0.12:
        out.append({"kind": "price_change", "percent": r.choice((3, 5, 8, 15))})
    if r.random() < 0.08:
        out.append({"kind": "approver_leave", "days": r.randint(2, 6)})
    if r.random() < 0.15:
        out.append({"kind": "tool_outage", "tool": r.choice(OUTAGE_TOOLS), "times": r.randint(1, 2)})
    return out


def preview(seed: int, days: int = 14, vendors: tuple[str, ...] = VENDORS) -> dict:
    return {"seed": seed, "vendors": {v: asdict(vendor_behaviour(seed, v)) for v in vendors},
            "world": [{"day": d, **e} for d in range(1, days + 1) for e in world_events(seed, d)]}
