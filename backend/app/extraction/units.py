"""Units: read "4000 A", "65 kA", "14 weeks", "USD 420,000" and compare them fairly.

Every unit belongs to a *dimension* (current, voltage, time, ...) and has a
factor to that dimension's *base* unit:   65 kA -> 65 x 1000 = 65 000 A.
Two values can only be compared when their dimensions match - "12 weeks" can
never be compared with "65 kA". Money keeps one dimension per currency, because
exchange rates change and Amber must not guess them.
"""
import re

# unit (lower case) -> (dimension, factor to the base unit, base unit shown to people)
UNITS: dict[str, tuple[str, float, str]] = {
    # electrical
    "a": ("current", 1, "A"), "amp": ("current", 1, "A"), "amps": ("current", 1, "A"),
    "ka": ("current", 1000, "A"),
    "v": ("voltage", 1, "V"), "kv": ("voltage", 1000, "V"),
    "hz": ("frequency", 1, "Hz"),
    "va": ("apparent_power", 1, "VA"), "kva": ("apparent_power", 1000, "VA"), "mva": ("apparent_power", 1e6, "VA"),
    "w": ("power", 1, "W"), "kw": ("power", 1000, "W"), "mw": ("power", 1e6, "W"),
    "tr": ("power", 3516.85, "W"), "rt": ("power", 3516.85, "W"),  # tons of refrigeration (cooling)
    # time
    "day": ("time", 1, "days"), "days": ("time", 1, "days"),
    "week": ("time", 7, "days"), "weeks": ("time", 7, "days"),
    "month": ("time", 30.4375, "days"), "months": ("time", 30.4375, "days"),
    "year": ("time", 365.25, "days"), "years": ("time", 365.25, "days"),
    # short durations (withstand times, response times) - kept apart from "time" (lead times in days), so a
    # 1 s withstand rating can never be compared with a 14-week delivery requirement
    "s": ("duration", 1, "s"), "sec": ("duration", 1, "s"), "second": ("duration", 1, "s"),
    "seconds": ("duration", 1, "s"), "ms": ("duration", 0.001, "s"),
    # mechanical
    "mm": ("length", 0.001, "m"), "m": ("length", 1, "m"),
    "pa": ("pressure", 1, "Pa"), "kpa": ("pressure", 1000, "Pa"), "bar": ("pressure", 100_000, "Pa"),
    "l/s": ("flow", 1, "l/s"), "m3/h": ("flow", 1 / 3.6, "l/s"), "cfm": ("flow", 0.4719474, "l/s"),
    "kg": ("mass", 1, "kg"),
    "db": ("sound", 1, "dB"), "dba": ("sound", 1, "dB"), "db(a)": ("sound", 1, "dB"),
    "%": ("percent", 1, "%"),
    "°c": ("temperature", 1, "°C"), "degc": ("temperature", 1, "°C"),
}

# Written forms that must match case-sensitively (a lone "a" or "m" is usually a word, not a unit).
CASE_SENSITIVE = {"A", "V", "W", "m", "TR", "RT", "MVA", "MW", "mm", "s", "ms"}  # "0.5S" is a class, not seconds

CURRENCIES = {"usd": "USD", "us$": "USD", "$": "USD", "eur": "EUR", "€": "EUR", "gbp": "GBP", "£": "GBP",
              "inr": "INR", "rs": "INR", "rs.": "INR", "₹": "INR"}


class UnitError(ValueError):
    pass


def dimension(unit: str) -> str:
    u = unit.strip().lower()
    if u in UNITS:
        return UNITS[u][0]
    if u in CURRENCIES:
        return f"money_{CURRENCIES[u]}"
    raise UnitError(f"Unknown unit '{unit}'")


def to_base(value: float, unit: str) -> float:
    """65, "kA" -> 65000.0 (amps). Money is already in its base unit."""
    u = unit.strip().lower()
    if u in CURRENCIES:
        return float(value)
    if u not in UNITS:
        raise UnitError(f"Unknown unit '{unit}'")
    return float(value) * UNITS[u][1]


def from_base(value: float, unit: str) -> float:
    u = unit.strip().lower()
    if u in CURRENCIES:
        return float(value)
    if u not in UNITS:
        raise UnitError(f"Unknown unit '{unit}'")
    return float(value) / UNITS[u][1]


def comparable(unit_a: str, unit_b: str) -> bool:
    try:
        return dimension(unit_a) == dimension(unit_b)
    except UnitError:
        return False


def parse_number(text: str) -> float:
    """'420,000' -> 420000.0 ; '0.5' -> 0.5"""
    return float(text.replace(",", "").replace(" ", ""))


# ---------------------------------------------------------------- finding quantities in text
_NUM = r"(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
_unit_words = sorted(UNITS, key=len, reverse=True)
UNIT_PATTERN = "|".join(re.escape(u) for u in _unit_words)
# "65 kA/1 s" holds two values; "1/2" (a digit before the slash) is a fraction, not a value
QUANTITY = re.compile(rf"(?<![\w.,-])(?<!\d/){_NUM}\s?({UNIT_PATTERN})(?!\w)", re.I)
MONEY = re.compile(r"(USD|US\$|EUR|GBP|INR|Rs\.?|[$€£₹])\s?" + _NUM, re.I)


def find_quantities(text: str) -> list[dict]:
    """Every "<number> <unit>" and "<currency> <number>" in the text, with its position.
    Returns [{value, unit, dimension, base, start, end}] in reading order."""
    out = []
    for m in QUANTITY.finditer(text):
        unit = m.group(2)
        key = unit.lower()
        if unit in CASE_SENSITIVE or key in {u.lower() for u in CASE_SENSITIVE}:
            # e.g. "a", "m", "w": only the exact written capitalisation counts
            canonical = next((c for c in CASE_SENSITIVE if c.lower() == key), None)
            if canonical and unit != canonical:
                continue
        value = parse_number(m.group(1))
        out.append({"value": value, "unit": unit, "dimension": UNITS[key][0], "base": to_base(value, key),
                    "start": m.start(), "end": m.end()})
    for m in MONEY.finditer(text):
        cur = CURRENCIES[m.group(1).lower()]
        value = parse_number(m.group(2))
        out.append({"value": value, "unit": cur, "dimension": f"money_{cur}", "base": value,
                    "start": m.start(), "end": m.end()})
    return sorted(out, key=lambda q: q["start"])
