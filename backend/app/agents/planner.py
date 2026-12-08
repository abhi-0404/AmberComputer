"""UNDERSTAND + PLAN.

The planner turns a plain-English instruction into a PlanDraft:
  understanding, objectives, constraints, missing information, ordered steps.

Two ways to CHOOSE skills, one way to FINISH the plan:
  * detect_skills()  - transparent keyword rules (demo mode + fallback)
  * plan_with_llm()  - an AI model chooses from the SAME skill library;
                       every answer is validated, unknown skills are rejected
  * build_plan()     - shared: attachments, dependencies, ordering, constraints
So plans stay executable and auditable whichever path produced them.
"""
import re
from dataclasses import dataclass, field
from datetime import date

from app.agents.skills import SKILLS, Skill

NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
                "nine": 9, "ten": 10, "fourteen": 14, "fifteen": 15, "twenty": 20, "thirty": 30}


@dataclass
class PlannedStep:
    skill: Skill
    params: dict
    reason: str  # why this step is in the plan


@dataclass
class PlanDraft:
    title: str
    understanding: str
    objectives: list[str]
    constraints: list[str]
    missing_information: list[str]
    steps: list[PlannedStep] = field(default_factory=list)
    planner: str = "demo-rules"


Picked = dict[str, tuple[dict, str]]  # skill key -> (params, reason)


def _has(text: str, *patterns: str) -> bool:
    return any(re.search(p, text) for p in patterns)


def _days_threshold(text: str) -> int | None:
    m = re.search(r"(?:more than|over|at least|greater than|>)\s*(\d+|[a-z]+)\s*(?:\(\d+\)\s*)?(?:calendar\s+)?days?", text)
    if not m:
        return None
    tok = m.group(1)
    return int(tok) if tok.isdigit() else NUMBER_WORDS.get(tok)


def clean_package(raw: object) -> str | None:
    """The AI's package name, made safe: letters and SINGLE spaces only ("415 V switchgear" -> "v switchgear").
    Spaces must survive: gluing the words ("vswitchgear") matched no bid (found by AmberBench, Phase 7)."""
    if not isinstance(raw, str):
        return None
    return re.sub(r"\s+", " ", re.sub(r"[^a-z]", " ", raw.lower())).strip()[:40] or None


def _package(text: str) -> str | None:
    m = re.search(r"([a-z]+)\s+(?:procurement|quotations?|quotes?|bids?|tenders?|offers?|package|specifications?)", text)
    if m and m.group(1) not in {"supplier", "the", "compare", "review", "all", "our", "technical", "vendor"}:
        return m.group(1)
    for word in ("switchgear", "generator", "chiller", "ahu", "busway", "steel", "transformer"):
        if word in text:
            return word
    return None


MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov",
                                      "dec"], 1)}
_DATE = (r"(\d{4}-\d{2}-\d{2}|\d{1,2}(?:st|nd|rd|th)?\s+[a-z]{3,9},?\s+\d{4}|[a-z]{3,9}\s+\d{1,2}(?:st|nd|rd|th)?,?"
         r"\s+\d{4})")
_CURRENCY = {"$": "USD", "us$": "USD", "usd": "USD", "€": "EUR", "eur": "EUR", "£": "GBP", "gbp": "GBP",
             "₹": "INR", "inr": "INR", "rs": "INR", "rs.": "INR"}
_SCALE = {"k": 1e3, "thousand": 1e3, "m": 1e6, "million": 1e6, "lakh": 1e5, "crore": 1e7}


def _parse_date(text: str) -> date | None:
    text = text.strip().lower().replace(",", "")
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
            return date.fromisoformat(text)
        parts = re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", text).split()
        if parts[0].isdigit():  # 15 march 2027
            d, m, y = parts
        else:                   # march 15 2027
            m, d, y = parts
        return date(int(y), MONTHS[m[:3]], int(d))
    except (ValueError, KeyError, IndexError):
        return None


def parse_goal(instruction: str) -> dict:
    """Goal words in an instruction -> plan parameters. Only what is really written; nothing is guessed.
    'Get the 480 V switchgear package ordered by 2027-03-15 within budget USD 420,000' ->
    {order_by: '2027-03-15', budget: 420000.0, currency: 'USD', voltage_v: 480.0}"""
    text, goal = instruction.lower(), {}
    m = re.search(r"\border(?:ed)?\b[^.;]{0,60}?\bby\s+" + _DATE, text)
    if m and (d := _parse_date(m.group(1))):
        goal["order_by"] = d.isoformat()
    m = re.search(r"\b(?:deliver(?:ed|y)?|on site|arrive[sd]?)\b[^.;]{0,40}?\bby\s+" + _DATE, text)
    if m and (d := _parse_date(m.group(1))):
        goal["need_by"] = d.isoformat()
    m = re.search(r"\b(?:budget(?:\s+of)?|within|under|not exceeding|max(?:imum)?(?:\s+of)?)\s+(?:a\s+)?"
                  r"(?:budget\s+(?:of\s+)?)?(us\$|usd|eur|gbp|inr|rs\.?|[$€£₹])\s?(\d[\d,]*(?:\.\d+)?)\s*"
                  r"(k|thousand|million|m|lakh|crore)?\b", text)
    if m:
        goal["budget"] = float(m.group(2).replace(",", "")) * _SCALE.get(m.group(3) or "", 1)
        goal["currency"] = _CURRENCY[m.group(1)]
    m = re.search(r"\b(\d+(?:\.\d+)?)\s?(kv|v)\b", text)
    if m and goal:  # a voltage only matters as part of a goal
        goal["voltage_v"] = float(m.group(1)) * (1000 if m.group(2) == "kv" else 1)
    return goal


def _title(instruction: str) -> str:
    first = re.split(r"[,.;:]|\band\b", instruction.strip(), maxsplit=1)[0].strip()
    first = first[:1].upper() + first[1:]
    return first if len(first) <= 70 else first[:67].rstrip() + "…"


def _pick(picked: Picked, key: str, reason: str, **params) -> None:
    if key not in picked:
        picked[key] = (dict(params), reason)
    else:
        picked[key][0].update({k: v for k, v in params.items() if v is not None})


# ---------------------------------------------------------------- rules
def detect_skills(instruction: str, default_overdue_days: int = 0) -> tuple[Picked, int | None, str | None]:
    """Read the instruction with transparent keyword rules."""
    text = instruction.lower()
    picked: Picked = {}

    def pick(key: str, reason: str, **params) -> None:
        _pick(picked, key, reason, **params)

    threshold = _days_threshold(text)
    package = _package(text)

    if "submittal" in text:
        pick("find_overdue_submittals", "You asked about submittals.",
             min_days_overdue=threshold if threshold is not None else default_overdue_days)
    if _has(text, r"missing (document|file|drawing|submittal)", r"documents? (are|is) missing", r"\bunfiled\b"):
        pick("check_missing_documents", "You asked about missing documents.")
    if _has(text, r"deliver", r"shipment", r"dispatch", r"\bequipment\b", r"lead time"):
        pick("review_delivery_status", "You mentioned deliveries or equipment.")
    if _has(text, r"specification", r"\bspecs?\b", r"technical"):
        pick("check_technical_specs", "You asked to check technical specifications.", package=package)
    if _has(text, r"quot", r"\bbids?\b", r"tender", r"\boffers?\b", r"procurement package", r"compare .*supplier"):
        pick("compare_quotations", "You asked to compare supplier quotations.", package=package)
    if _has(text, r"schedule", r"programme", r"critical path", r"dependenc", r"\bimpact", r"\bresolve\b"):
        pick("analyse_schedule_impact", "You asked about schedule effects.")
    if _has(text, r"\brisks?\b"):
        pick("assess_risks", "You asked Amber to identify risks.")
    if _has(text, r"recover", r"mitigat", r"catch up", r"\bresolve\b"):
        pick("recovery_plan", "You asked for a way to recover or resolve delays.")
    if _has(text, r"recommend", r"\badvise\b", r"which supplier", r"best (supplier|offer)") and (
            "compare_quotations" in picked or package):
        pick("purchase_recommendation", "You asked for a purchase recommendation.", package=package)
        pick("compare_quotations", "Needed for the recommendation.", package=package)
    if _has(text, r"e-?mails?", r"follow[- ]?ups?", r"\bchase\b", r"\bremind", r"\bcontact\b", r"write to",
            r"\bnotify\b", r"\bresolve\b"):
        pick("draft_vendor_emails", "You asked Amber to contact vendors.")
    if _has(text, r"update (the )?(submittal )?(tracker|records?|register)"):
        pick("update_project_records", "You asked Amber to keep the records up to date.")
    if _has(text, r"vendor", r"supplier", r"responsible", r"subcontractor") and (
            "find_overdue_submittals" in picked or "review_delivery_status" in picked):
        pick("identify_responsible_vendors", "You asked who is responsible.")
    return picked, threshold, package


# ---------------------------------------------------------------- shared finishing
def build_plan(picked: Picked, *, instruction: str, project_name: str, deadline: date | None,
               threshold: int | None, package: str | None, attachments: list[dict] | None = None,
               planner: str = "demo-rules", title: str | None = None, understanding: str | None = None,
               extra_missing: list[str] | None = None) -> PlanDraft:
    text = instruction.lower()
    picked = {k: (dict(p), r) for k, (p, r) in picked.items()}

    def pick(key: str, reason: str, **params) -> None:
        _pick(picked, key, reason, **params)

    if attachments:
        pick("review_attachments", "You attached files to this job.", document_ids=[a["id"] for a in attachments])

    # A GOAL ("ordered by <date> within budget <X>") -> the whole procurement flow, up to a PO draft
    goal = parse_goal(instruction)
    if goal and (package or "compare_quotations" in picked):
        pick("compare_quotations", "Your goal needs the supplier offers compared.", package=package)
        pick("purchase_recommendation", "Your goal needs one offer chosen.", package=package, **goal)
        if goal.get("order_by") or goal.get("need_by"):
            pick("check_lead_times", "You gave a date, so each offer's delivery date is checked.", package=package,
                 **goal)
        if _has(text, r"\border(?:ed)?\b", r"\bbuy\b", r"\bprocure", r"\bpurchase order"):
            pick("draft_purchase_order", "You asked for the package to be ordered.", package=package, **goal)
    understood = any(k != "review_attachments" for k in picked)
    if not understood and not attachments:
        pick("search_project_records", "Amber has no dedicated capability for this yet, so it starts by "
                                       "searching project records.", query=instruction)

    # Contacting vendors always means: send only after approval, then track replies
    if "draft_vendor_emails" in picked or "update_project_records" in picked:
        pick("draft_vendor_emails", "You asked Amber to contact vendors.")
        pick("send_approved_emails", "Emails are sent only after your approval.")
        pick("track_vendor_replies", "Amber keeps track of the replies.")

    # Add dependencies (a skill may need another skill's output)
    changed = True
    while changed:
        changed = False
        for key in list(picked):
            s = SKILLS[key]
            for req in s.requires:
                if req not in picked:
                    extra = {"package": package} if req in ("check_technical_specs", "compare_quotations") else {}
                    pick(req, f"Needed before '{s.title}'.", **extra)
                    changed = True
            if s.requires_any and not any(r in picked for r in s.requires_any):
                pick("find_overdue_submittals" if "submittal" in text else "review_delivery_status",
                     f"Needed before '{s.title}'.")
                changed = True

    pick("final_report", "Every job ends with a report and its evidence.")
    steps = sorted((PlannedStep(SKILLS[k], p, r) for k, (p, r) in picked.items()), key=lambda ps: ps.skill.rank)

    constraints = [f"Project: {project_name}"]
    if threshold is not None:
        constraints.append(f"Only items more than {threshold} days overdue")
    if package:
        constraints.append(f"Package: {package}")
    if deadline:
        constraints.append(f"Finish by {deadline.isoformat()}")
    if attachments:
        constraints.append(f"Use the {len(attachments)} attached file(s)")
    if goal.get("budget"):
        constraints.append(f"Budget: {goal['currency']} {goal['budget']:,.0f}")
    if goal.get("order_by"):
        constraints.append(f"Order placed by {goal['order_by']}")
    if goal.get("need_by"):
        constraints.append(f"Delivered by {goal['need_by']}")
    if "draft_vendor_emails" in picked:
        constraints.append("No email is sent without your approval")
    if "draft_purchase_order" in picked:
        constraints.append("No purchase order is placed without your approval")
    constraints.append("Use only project records - never invent missing information")

    missing = list(extra_missing or [])
    if "find_overdue_submittals" in picked and threshold is None and _has(text, r"overdue|late"):
        days = picked["find_overdue_submittals"][0].get("min_days_overdue", 0)
        missing.append(f"No overdue threshold given - Amber will include submittals more than {days} days overdue "
                       "(you can change this default in Settings).")
    if ("compare_quotations" in picked or "check_technical_specs" in picked) and not package:
        missing.append("No equipment package named - Amber will compare all available quotations.")
    if not understood:
        missing.append("Amber could not match this request to a specific capability. It will "
                       + ("read your attached files" if attachments else "search project records")
                       + " and report what it finds, rather than guess.")

    objectives = [s.skill.objective for s in steps]
    plain = instruction.strip().rstrip(".")
    understanding = understanding or (
        f"You want Amber to {plain[:1].lower()}{plain[1:]} for {project_name}. "
        f"Amber will do this in {len(steps)} steps"
        + (", asking for your approval before anything is sent." if "draft_vendor_emails" in picked else
           ", asking for your approval before anything is ordered." if "draft_purchase_order" in picked else ".")
    )
    if goal and "draft_purchase_order" in picked and not goal.get("budget"):
        missing.append("No budget given - Amber will use the budget in the specification, if it states one.")
    return PlanDraft(title or _title(instruction), understanding, objectives, constraints, missing, steps, planner)


def plan_instruction(instruction: str, project_name: str, deadline: date | None = None, *,
                     attachments: list[dict] | None = None, default_overdue_days: int = 0) -> PlanDraft:
    """Rule-based planner (demo mode, and the fallback when an AI model is unavailable)."""
    picked, threshold, package = detect_skills(instruction, default_overdue_days)
    return build_plan(picked, instruction=instruction, project_name=project_name, deadline=deadline,
                      threshold=threshold, package=package, attachments=attachments)


_CONDITION = re.compile(r"\b(?:(?:more|less|fewer|greater|longer|shorter) than|at (?:least|most)|over|under|"
                        r"top|above|below)\s+(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten)\b[^.?!,;]{0,20}",
                        re.I)
_TAKES_A_NUMBER = ("find_overdue_submittals", "draft_purchase_order", "purchase_recommendation", "investigate")


def unapplied_condition(instruction: str, picked: dict) -> str | None:
    """A numeric condition in the question ("more than 10 days") that no chosen skill can apply, or None.
    Only these skills take a number; e.g. the delivery review lists EVERY delay and cannot filter."""
    m = _CONDITION.search(instruction)
    if not m or any(k in picked for k in _TAKES_A_NUMBER):
        return None
    return m.group(0).strip()


# ---------------------------------------------------------------- AI planner
PLANNER_SYSTEM = (
    "You are the planning module of Amber Computer, an AI construction project engineer. "
    "Choose which capabilities (skills) are needed to complete the user's instruction. You may ONLY use skill "
    "keys from the list provided - never invent skills. If the instruction needs something no skill provides, "
    "say so in missing_information instead of guessing. Never invent project facts. "
    "If no specific skill answers the question (e.g. cross-checking two tables, a custom summary, a look-ahead), "
    "choose `investigate` - the Analyst Agent then works it out from the records with tools."
)


def plan_with_llm(provider, instruction: str, project_name: str, deadline: date | None = None, *,  # noqa: ANN001
                  attachments: list[dict] | None = None, default_overdue_days: int = 0) -> PlanDraft:
    """Ask a language model to choose skills from the SAME library, then validate everything it says.
    Raises ProviderError if the model fails or answers with nothing usable."""
    from app.ai.providers import ProviderError

    choosable = {k: s for k, s in SKILLS.items() if k not in ("final_report", "review_attachments")}
    catalog = "\n".join(f"- {k}: {s.title}. {s.description}" for k, s in choosable.items())
    files = f"Attached files: {', '.join(a['title'] for a in attachments)}\n" if attachments else ""
    prompt = (
        f"Project: {project_name}\nInstruction: {instruction}\n{files}\nAvailable skills:\n{catalog}\n\n"
        "Return JSON with keys: title (max 70 chars), understanding (1-2 plain sentences addressed to the user), "
        "skills (list of {key, reason}), parameters ({min_days_overdue: integer or null, package: lower-case "
        "equipment word or null}), missing_information (list of short strings)."
    )
    data = provider.complete_json(PLANNER_SYSTEM, prompt)

    picked: Picked = {}
    rejected: list[str] = []
    for item in data.get("skills") or []:
        key = item.get("key") if isinstance(item, dict) else item
        reason = str(item.get("reason") or "Chosen by the AI planner.")[:200] if isinstance(item, dict) else \
            "Chosen by the AI planner."
        if key in choosable:
            picked[key] = ({}, reason)
        elif key:
            rejected.append(str(key)[:40])
    if not picked and not attachments:
        raise ProviderError("The AI planner chose no usable skills")

    params = data.get("parameters") or {}
    raw_t = params.get("min_days_overdue")
    threshold = int(raw_t) if isinstance(raw_t, (int, float)) and 0 <= raw_t <= 365 else None
    package = clean_package(params.get("package"))
    if "find_overdue_submittals" in picked:
        picked["find_overdue_submittals"][0]["min_days_overdue"] = (
            threshold if threshold is not None else default_overdue_days)
    for k in ("check_technical_specs", "compare_quotations", "purchase_recommendation"):
        if k in picked:
            picked[k][0]["package"] = package
    if "search_project_records" in picked:
        picked["search_project_records"][0]["query"] = instruction

    condition = unapplied_condition(instruction, picked)
    if condition:  # found by live AmberBench: "slipped by more than 10 days" was answered with ALL slipped deliveries
        picked["investigate"] = ({}, f"Your question has a condition (\"{condition}\") that the other steps "
                                     "cannot apply, so the Analyst Agent applies it to the records.")
    extra = [str(m)[:200] for m in (data.get("missing_information") or []) if m][:5]
    if rejected:
        extra.append(f"The AI suggested unknown skills that were ignored: {', '.join(rejected[:3])}.")
    return build_plan(picked, instruction=instruction, project_name=project_name, deadline=deadline,
                      threshold=threshold, package=package, attachments=attachments, planner=f"ai:{provider.label}",
                      title=str(data.get("title") or "")[:70] or None,
                      understanding=str(data.get("understanding") or "")[:600] or None, extra_missing=extra)
