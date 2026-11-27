from datetime import date

from app.agents.specialists.base import Specialist, ev, money
from app.agents.types import SpecialistResult, StepContext

FORM_ORDER = ["1", "2a", "2b", "3a", "3b", "4a", "4b"]
# requirement key -> how to read the offered value from a quotation
OFFERED = {
    "delivery_weeks": lambda q: q["lead_time_weeks"],
    "budget": lambda q: q["amount"],
}


def _check(rule: str, required, offered) -> str:
    """Return pass | fail | unknown for one requirement."""
    if offered is None:
        return "unknown"
    if rule == "min":
        return "pass" if offered >= required else "fail"
    if rule == "max":
        return "pass" if offered <= required else "fail"
    if rule == "true":
        return "pass" if offered is True else "fail"
    if rule == "min_form":
        return "pass" if FORM_ORDER.index(str(offered).lower()) >= FORM_ORDER.index(str(required).lower()) else "fail"
    if rule == "min_ip":
        return "pass" if int(str(offered)[2:]) >= int(str(required)[2:]) else "fail"
    return "unknown"


class ProcurementAgent(Specialist):
    key = "procurement"
    name = "Procurement Agent"
    purpose = "Analyses supplier quotations, compares prices, checks procurement requirements and prepares purchase recommendations."
    capabilities = ["Compare quotations", "Check offers against specifications", "Track purchase orders",
                    "Review delivery dates", "Prepare purchase recommendations"]

    def skill_review_delivery_status(self, ctx: StepContext) -> SpecialistResult:
        ctx.tools.run("read_purchase_orders")
        rows = ctx.tools.run("read_delivery_records")["deliveries"]
        delayed = [r for r in rows if r["slip_days"] > 0 and r["status"] != "delivered"]
        return SpecialistResult(
            summary=(f"Checked {len(rows)} deliveries: {len(delayed)} delayed "
                     f"({', '.join(d['item'] + ' +' + str(d['slip_days']) + ' d' for d in delayed)})."
                     if delayed else f"Checked {len(rows)} deliveries: none are delayed."),
            findings=[{"label": f"{d['item']} ({d['po_number']})",
                       "detail": f"Planned {d['planned_date']}, now {d['revised_date']} (+{d['slip_days']} days) · "
                                 f"{d['vendor']}. {d['notes']}", "vendor_id": d["vendor_id"]} for d in delayed],
            evidence=[ev("delivery", d["id"], f"Delivery record {d['po_number']} – {d['item']}", "Delivery records")
                      for d in delayed],
            assumptions=["Revised dates are the latest dates recorded from vendors."],
            confidence=0.9, data={"delayed": delayed, "deliveries": rows},
        )

    def skill_compare_quotations(self, ctx: StepContext) -> SpecialistResult:
        package = ctx.params.get("package")
        quotes = ctx.tools.run("list_quotations", package_keyword=package)["quotations"]
        spec = ctx.prior.get("check_technical_specs", {})
        reqs = spec.get("requirements", [])
        if not quotes:
            return SpecialistResult(status="partial", summary="No quotations were found for this package.",
                                    missing_information=["Supplier quotations"], confidence=0.4,
                                    data={"comparison": [], "requirements": reqs})
        comparison, missing, findings = [], [], []
        for q in quotes:
            checks = []
            for r in reqs:
                offered = OFFERED[r["key"]](q) if r["key"] in OFFERED else q["details"].get(r["key"])
                result = _check(r["rule"], r["value"], offered)
                checks.append({"requirement": r["label"], "required": r["value"], "offered": offered, "result": result})
                if result == "unknown":
                    missing.append(f"{q['vendor']} ({q['reference']}): {r['label']} not stated")
            fails = [c for c in checks if c["result"] == "fail"]
            unknown = [c for c in checks if c["result"] == "unknown"]
            comparison.append({**q, "checks": checks, "fails": len(fails), "unknowns": len(unknown),
                               "compliant": not fails and not unknown})
            findings.append({
                "label": f"{q['vendor']} – {q['reference']} – {money(q['amount'], q['currency'])}",
                "detail": (f"Meets all {len(checks)} requirements" if not fails and not unknown else
                           f"{len(fails)} not met ({', '.join(c['requirement'] for c in fails) or 'none'}); "
                           f"{len(unknown)} unknown") + f" · lead time {q['lead_time_weeks']} weeks",
            })
        expiring = [q for q in quotes if (date.fromisoformat(q["valid_until"]) - date.today()).days <= 30]
        return SpecialistResult(
            summary=f"Compared {len(quotes)} quotations against {len(reqs)} requirements: "
                    f"{sum(c['compliant'] for c in comparison)} fully compliant.",
            findings=findings,
            evidence=[ev("quotation", q["id"], f"{q['vendor']} {q['reference']}", "Quotation") for q in quotes]
                     + ([ev("document", spec["spec_document"]["id"], spec["spec_document"]["title"],
                            spec["spec_document"]["filename"])] if spec.get("spec_document") else []),
            assumptions=["Values not stated in a quotation are treated as unknown, not as compliant."],
            missing_information=missing if reqs else ["Specification requirements to compare against"],
            recommendations=[f"{q['vendor']} quotation {q['reference']} expires on {q['valid_until']}." for q in expiring],
            confidence=0.85 if reqs else 0.5,
            data={"comparison": comparison, "requirements": reqs},
        )

    def skill_purchase_recommendation(self, ctx: StepContext) -> SpecialistResult:
        comparison = ctx.prior.get("compare_quotations", {}).get("comparison", [])
        if not comparison:
            return SpecialistResult(status="partial", summary="No comparison available, so no recommendation was made.",
                                    missing_information=["Quotation comparison"], confidence=0.3)
        cheapest = min(comparison, key=lambda c: c["amount"])
        compliant = sorted((c for c in comparison if c["compliant"]), key=lambda c: c["amount"])
        conflicts, recs = [], []
        if compliant:
            best = compliant[0]
            if best["id"] != cheapest["id"]:
                conflicts.append(
                    f"Lowest price ({cheapest['vendor']}, {money(cheapest['amount'])}) does not meet the specification "
                    f"({cheapest['fails']} requirement(s) not met, {cheapest['unknowns']} unknown). The lowest compliant "
                    f"offer is {best['vendor']} at {money(best['amount'])}. Amber did not choose on price alone.")
            summary = (f"Recommend {best['vendor']} ({best['reference']}) at {money(best['amount'], best['currency'])}, "
                       f"lead time {best['lead_time_weeks']} weeks - it meets every specification requirement.")
            recs = [summary, "Confirm the quotation validity date before placing the order.",
                    "No purchase order has been placed. Placing one would need your approval."]
            status, confidence = "completed", 0.85
        else:
            best = None
            summary = "No quotation meets every requirement. Amber recommends asking suppliers to clarify before deciding."
            recs = [f"Ask {c['vendor']} to address {c['fails']} gap(s) and {c['unknowns']} unknown item(s)." for c in comparison]
            status, confidence = "partial", 0.6
        return SpecialistResult(
            status=status, summary=summary,
            findings=[{"label": f"{c['vendor']} {c['reference']}",
                       "detail": f"{money(c['amount'])} · {'compliant' if c['compliant'] else 'not compliant'}"}
                      for c in comparison],
            evidence=[ev("quotation", c["id"], f"{c['vendor']} {c['reference']}", "Quotation") for c in comparison],
            conflicts=conflicts, recommendations=recs, confidence=confidence,
            data={"recommended_quotation_id": best["id"] if best else None},
        )
