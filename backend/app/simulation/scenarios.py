"""Deterministic vendor behaviour for the demo (clearly simulated).

Each vendor behaves differently so the demo shows realistic situations:
  - replies quickly / slowly / never (timeout)
  - promises a submission date
  - changes a delivery date (better or worse)
  - writes FIRMLY ("will submit by 12 December") or VAGUELY ("should ship around the
    20th, subject to the mill"). Replies are plain text: Amber must read them itself.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class VendorScenario:
    reply_after_days: int | None  # None = never replies
    commit_in_days: int  # promised submission = today + this
    delivery_shift_days: int  # change to the revised delivery date (negative = earlier)
    note: str
    style: str = "firm"  # firm | firm_iso | vague - how the vendor writes about dates
    twist: str = "none"  # Phase 6 seeded surprises: none | partial | contradictory | wrong_sender | silent


SCENARIOS: dict[str, VendorScenario] = {
    "ven_northbeam": VendorScenario(1, 3, 0, "Apologies - the engineer was on leave.", "firm"),
    "ven_sentinel": VendorScenario(1, 2, 0, "Certificates are with the test lab.", "firm_iso"),
    "ven_clearair": VendorScenario(2, 6, -5, "Good news: we sourced fan motors from a second supplier.", "firm"),
    "ven_voltline": VendorScenario(3, 10, 2, "The mill has slipped again; we are chasing daily.", "vague"),
    "ven_meridian": VendorScenario(None, 0, 0, ""),
}
DEFAULT = VendorScenario(2, 7, 0, "")
REPLY_TIMEOUT_DAYS = 5  # Amber stops waiting after this many simulated days


def scenario_for(vendor_id: str | None) -> VendorScenario:
    return SCENARIOS.get(vendor_id or "", DEFAULT)
