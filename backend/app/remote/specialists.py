"""The remote specialists. Plain functions: contract input in, contract output out.

They know nothing about Amber, its database or each other - everything they need arrives in the input.

  quick_estimate    DELIBERATELY IMPERFECT. Counts the quoted lead time from the order date. It ignores
                    conditions ("12 weeks AFTER APPROVAL OF DRAWINGS") and the supplier's track record.
                    This is the kind of shortcut a real tool takes; Phase 4 must show Amber catching it.
  history_estimate  An independent method: works out WHEN the lead time starts, then adds how late this
                    supplier's past deliveries actually were.
"""
import re
from datetime import timedelta
from statistics import mean

from app.remote.contracts import LeadTimeIn, LeadTimeOut

# "after approval of drawings", "from receipt of approved shop drawings", "following sign-off" ...
# ("from order" / "from receipt of order" is NOT a condition: the clock starts at the order.)
_CONDITIONAL_START = re.compile(
    r"\b(after|from|following|upon|subject to)\b[^.;]{0,40}?\b(approv\w*|drawings?|release|sign[- ]?off|"
    r"acceptance|submittals?)\b", re.I)


def _days(weeks: float) -> int:
    return round(weeks * 7)


def quick_estimate(inp: LeadTimeIn) -> LeadTimeOut:
    likely = inp.order_date + timedelta(days=_days(inp.lead_time_weeks))
    return LeadTimeOut(
        earliest=max(inp.order_date, likely - timedelta(days=7)), likely=likely, latest=likely + timedelta(days=7),
        method=f"{inp.lead_time_weeks:g} weeks counted from the order date ({inp.order_date.isoformat()}).",
        basis=["The quoted lead time starts on the day the order is placed."])


def history_estimate(inp: LeadTimeIn) -> LeadTimeOut:
    basis = []
    cond = _CONDITIONAL_START.search(inp.lead_time_quote or "")
    start = inp.order_date
    if cond:
        start += timedelta(days=inp.approval_days)
        basis.append(f"The bid says the lead time starts '{cond.group(0).strip()}', so {inp.approval_days} days "
                     "for that are added before the lead time begins.")
    else:
        basis.append("The bid states no condition, so the lead time starts at the order.")
    base = start + timedelta(days=_days(inp.lead_time_weeks))
    late = [max(0, s) for s in inp.vendor_slip_days]
    typical = round(mean(late)) if late else 0
    worst = max(late, default=0)
    basis.append(f"{inp.vendor}'s past deliveries slipped by {typical} days on average (worst {worst}) "
                 f"over {len(late)} record(s)." if late else f"No delivery history for {inp.vendor}: no slip added.")
    likely = base + timedelta(days=typical)
    return LeadTimeOut(
        earliest=base, likely=likely, latest=likely + timedelta(days=max(7, worst - typical)),
        method="Lead time counted from when it really starts, plus the supplier's typical delay.", basis=basis)


IMPLEMENTATIONS = {"leadtime_quick": quick_estimate, "leadtime_history": history_estimate}
