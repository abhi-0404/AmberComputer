"""Calibration eval: when Amber says it is sure, is it right more often?

A confidence number is only useful if it MEANS something: of all the dates Amber reads with
90% confidence, about 9 in 10 should turn out right. This eval checks that for the vendor-reply
reader (app/extraction/replies.py), which turns emails like "delivery is now confirmed for
9 December" or "should ship around the 20th, subject to the mill" into dates with a confidence.

How it works (no API key, deterministic with a seed):
  1. A small WORLD MODEL decides what each vendor really does. Its behaviour is an ASSUMPTION,
     written down in BEHAVIOUR below - firm promises are usually kept, vague ones drift, and
     conditional ones often slip. Real calibration needs real delivery outcomes; this checks that
     Amber's confidence ranks answers the right way under a stated, plausible world.
  2. The vendor writes a reply in one of three styles. Amber's reader reads it (the same code
     the app uses) and gives a date window and a confidence.
  3. "Right" = the real date falls inside the window Amber read (with TOLERANCE_DAYS of slack).

Reported:
  buckets               accuracy per confidence level (high / medium / low)
  brier                 mean (confidence - outcome)^2; 0 is perfect, 0.25 = always saying 50%
  brier_if_always_sure  the same if Amber claimed 100% every time (the bar to beat)
  table                 a printable summary

Run it:  backend> .venv\\Scripts\\python -m eval.calibration
"""
import random
from datetime import date, timedelta

from app.agents.confidence import HIGH, MEDIUM
from app.extraction.replies import read_reply

TOLERANCE_DAYS = 2
TODAY = date(2026, 12, 7)  # fixed, so the eval gives the same answer every day
ITEM = {"kind": "delivery", "id": "del_1", "ref": "PO-1004", "name": "switchgear", "field": "revised_date"}

# What vendors REALLY do (the world model's assumptions): chance the stated date holds, and how far
# it moves otherwise (days, uniform range).
BEHAVIOUR = {
    "firm": {"keeps": 0.9, "slip": (3, 15)},
    "approximate": {"keeps": 0.7, "drift_sd": 3.0, "slip": (5, 20)},  # "keeps" = lands near the stated day
    "conditional": {"keeps": 0.35, "slip": (5, 30)},
}


def _reply(style: str, stated: date) -> str:
    when = f"{stated.day} {stated:%B %Y}"
    if style == "firm":
        line = f"- PO-1004 switchgear: delivery is now confirmed for {when}."
    elif style == "approximate":
        line = f"- PO-1004 switchgear: should ship around {stated.day} {stated:%B}."
    else:
        line = (f"- PO-1004 switchgear: delivery {when}, subject to the mill confirming our copper allocation.")
    return f"Hello,\n\n{line}\n\nRegards,\nVoltline Electrical Systems"


def _reality(style: str, stated: date, rng: random.Random) -> date:
    b = BEHAVIOUR[style]
    if rng.random() < b["keeps"]:
        if style == "approximate":
            return stated + timedelta(days=round(rng.gauss(0, b["drift_sd"])))
        return stated
    return stated + timedelta(days=rng.randint(*b["slip"]))


def _level(p: float) -> str:
    return "high" if p >= HIGH else "medium" if p >= MEDIUM else "low"


def run(n: int = 300, seed: int = 7) -> dict:
    rng = random.Random(seed)
    cases = []
    for _ in range(n):
        style = rng.choice(list(BEHAVIOUR))
        stated = TODAY + timedelta(days=rng.randint(5, 60))
        read = read_reply(_reply(style, stated), [ITEM], TODAY)
        if not read["items"]:
            cases.append({"style": style, "p": 0.0, "right": False, "unread": True})
            continue
        it = read["items"][0]
        actual = _reality(style, stated, rng)
        lo = date.fromisoformat(it["earliest"]) - timedelta(days=TOLERANCE_DAYS)
        hi = date.fromisoformat(it["latest"]) + timedelta(days=TOLERANCE_DAYS)
        cases.append({"style": style, "p": it["confidence"], "right": lo <= actual <= hi, "unread": False})

    buckets = []
    for lvl in ("high", "medium", "low"):
        sel = [c for c in cases if _level(c["p"]) == lvl]
        buckets.append({"level": lvl, "n": len(sel),
                        "mean_confidence": round(sum(c["p"] for c in sel) / len(sel), 3) if sel else None,
                        "accuracy": round(sum(c["right"] for c in sel) / len(sel), 3) if sel else None})
    brier = sum((c["p"] - c["right"]) ** 2 for c in cases) / len(cases)
    sure = sum((1 - c["right"]) ** 2 for c in cases) / len(cases)
    rows = [f"{'level':<8}{'n':>5}{'says':>8}{'right':>8}"] + [
        f"{b['level']:<8}{b['n']:>5}{(b['mean_confidence'] or 0):>8.0%}{(b['accuracy'] or 0):>8.0%}" for b in buckets]
    rows.append(f"Brier score {brier:.3f} (always-100% would score {sure:.3f}; lower is better)")
    return {"cases": len(cases), "unread": sum(c["unread"] for c in cases), "buckets": buckets,
            "brier": round(brier, 4), "brier_if_always_sure": round(sure, 4), "table": "\n".join(rows)}


if __name__ == "__main__":
    print(run()["table"])
