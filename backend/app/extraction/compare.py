"""The general comparator: does an offered value meet a requirement?

One function, no built-in answers. It knows only operators (>=, <=, =, yes), units
(via units.py) and ordered scales (from domain.json):

    check({"operator": ">=", "value": 4000, "unit": "A"}, {"value": 4, "unit": "kA"})  -> pass
    check({"operator": "<=", "value": 14, "unit": "weeks"}, {"value": 120, "unit": "days"}) -> fail
    check(requirement, None)                                                         -> unknown

"Not stated" is UNKNOWN, never FAIL - Amber does not punish a bid for silence,
and does not reward it either (it is not compliant until confirmed).
"""
from app.extraction.mentions import domain
from app.extraction.units import UnitError, comparable, to_base

TOLERANCE = 1e-6


def _scale_rank(scale: str, value: str) -> tuple[int, ...] | None:
    sc = domain()["scales"].get(scale)
    if not sc:
        return None
    v = str(value).strip()
    if sc.get("compare") == "digits":  # IP54: each digit must be at least as good
        digits = "".join(ch for ch in v if ch.isdigit())
        return tuple(int(ch) for ch in digits) or None
    order = [o.lower() for o in sc["order"]]
    v = v.lower().removeprefix(sc.get("prefix", "").lower()).strip()
    return (order.index(v),) if v in order else None


def _num(req_value, req_unit: str, off_value, off_unit: str) -> tuple[float, float] | None:
    try:
        r, o = float(req_value), float(off_value)
    except (TypeError, ValueError):
        return None
    if not req_unit and not off_unit:
        return r, o
    if not comparable(req_unit or "", off_unit or ""):
        return None
    try:
        return to_base(r, req_unit), to_base(o, off_unit)
    except UnitError:
        return None


def check(req: dict, offer: dict | None) -> dict:
    """-> {"result": pass|fail|unknown, "reason": plain words}"""
    if offer is None or offer.get("value") in (None, ""):
        return {"result": "unknown", "reason": "not stated in the offer"}
    if offer.get("disputed"):
        return {"result": "unknown", "reason": "two readers disagree about the offered value - a person must check"}
    if offer.get("negated"):
        return {"result": "unknown", "reason": "the offer says this is still to follow / not included"}
    op = req["operator"]

    if op == "yes":
        ok = offer["value"] is True or (str(offer["value"]).lower().replace(" ", "")
                                        == str(req["value"]).lower().replace(" ", ""))
        return {"result": "pass" if ok else "unknown",
                "reason": "stated in the offer" if ok else "compliance not stated"}

    if req.get("scale"):
        r, o = _scale_rank(req["scale"], req["value"]), _scale_rank(req["scale"], offer["value"])
        if r is None or o is None or len(r) != len(o):
            return {"result": "unknown", "reason": f"cannot place '{offer['value']}' on the {req['scale']} scale"}
        if op == ">=":
            ok = all(a >= b for a, b in zip(o, r))
        elif op == "<=":
            ok = all(a <= b for a, b in zip(o, r))
        else:
            ok = o == r
        return {"result": "pass" if ok else "fail", "reason": f"{offer['value']} vs required {req['value']}"}

    pair = _num(req["value"], req.get("unit", ""), offer["value"], offer.get("unit", ""))
    if pair is None:
        return {"result": "unknown",
                "reason": f"cannot compare {offer.get('value')} {offer.get('unit', '')} with "
                          f"{req['value']} {req.get('unit', '')} (different units)"}
    r, o = pair
    eps = TOLERANCE * max(1.0, abs(r))
    ok = o >= r - eps if op == ">=" else o <= r + eps if op == "<=" else abs(o - r) <= eps
    return {"result": "pass" if ok else "fail",
            "reason": f"offered {offer['value']} {offer.get('unit', '')} vs required {op} {req['value']} "
                      f"{req.get('unit', '')}".replace("  ", " ").strip()}
