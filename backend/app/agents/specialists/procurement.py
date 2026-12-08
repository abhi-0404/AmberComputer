"""Procurement Agent. Offers are READ FROM THE BID DOCUMENTS (PDF/XLSX/...) and compared with the
specification by the general comparator (extraction/compare.py) - no switchgear rules in code."""
from datetime import date

from sqlalchemy import select

from app.models.common import utcnow
from app import clock
from app.agents.specialists.base import Specialist, ev, money
from app.agents.types import SpecialistResult, StepContext
from app.citations import evidence as evidence_ref
from app.extraction.compare import check
from app.extraction.offers import ai_offer, commercial, rules_offer
from app.extraction.requirements import describe
from app.models import ApprovalRequest, ProjectDocument, Quotation, SpecialistConflict
from app.services.journal import add_event, log_activity


def _offers(ctx: StepContext, text: str, reqs: list[dict], who: str) -> tuple[dict, list[str], list[str]]:
    """What a bid offers for each requirement -> (offers, conflicts, dropped). AI first when configured,
    with the rules reader as a second opinion; rules alone otherwise."""
    from app.ai.providers import ProviderError

    rules = rules_offer(text, reqs)
    if not ctx.llm:
        return rules, [], []
    try:
        ai, dropped = ai_offer(ctx.llm, text, reqs)
    except ProviderError as e:
        log_activity(ctx.db, job_id=ctx.job.id, step_id=ctx.step.id, category="error", status="info",
                     action=f"AI offer reader unavailable for {who} - used the rules reader", error_details=str(e))
        return rules, [], []
    conflicts, merged = [], {}
    for r in reqs:
        a, b = ai.get(r["key"]), rules.get(r["key"])
        merged[r["key"]] = a or (b and {**b, "how": f"{b['how']} (rules reader; the AI did not report it)"})
        if a and b and check({"operator": "=", "value": a["value"], "unit": a.get("unit", ""),
                              "scale": r.get("scale")}, b)["result"] == "fail":
            merged[r["key"]] = {**a, "disputed": True}  # neither reading is trusted until a person checks
            conflicts.append(f"{who} - {r['label']}: the AI read {a['value']} {a.get('unit', '')} "
                             f"(p.{a['page']}), the rules reader read {b['value']} {b.get('unit', '')} "
                             f"(p.{b['page']}). Please check the bid.")
    return merged, conflicts, dropped


def _price_text(c: dict) -> str:
    return money(c["amount"], c.get("currency") or "USD") if c.get("amount") is not None else "an unstated price"


def _budget(params: dict, requirements: list[dict]) -> tuple[float | None, str | None, str]:
    """The budget to respect: yours (from the instruction) first, else the specification's own."""
    if params.get("budget"):
        return float(params["budget"]), params.get("currency") or "USD", "your instruction"
    for r in requirements:  # "Budget: USD 420,000" in the spec is a money requirement with operator <=
        if str(r.get("dimension", "")).startswith("money_") and r.get("operator") == "<=":
            return float(r["value"]), r["dimension"].removeprefix("money_"), \
                f"the specification (p.{r['page']}: \"{r['quote']}\")"
    return None, None, ""


def _bid_citations(ctx: StepContext, bid: dict) -> list[dict]:
    """Page + quote for the price and lead time, read from the bid document itself."""
    doc = ctx.db.get(ProjectDocument, bid["document_id"])
    terms = commercial(doc.content_text) if doc else {}
    who = f"{bid['vendor']} ({bid['reference']})"
    return [evidence_ref("document", doc.id, f"{who}: {what}", doc.filename, page=q["page"], quote=q["quote"],
                         grounded=True)
            for what, q in (("price", terms.get("price_quote")), ("lead time", terms.get("lead_quote"))) if q]


def _bids(ctx: StepContext, package: str | None) -> list[dict]:
    """Every bid for the package: quotation records (with their documents), plus uploaded quotation
    documents that no record points to yet - a brand-new bid PDF is compared too."""
    quotes = ctx.tools.run("list_quotations", package_keyword=package)["quotations"]
    linked = set(ctx.db.scalars(select(Quotation.document_id).where(Quotation.project_id == ctx.project_id)))
    word = (package or "").lower().split()[-1:] if package else []
    for d in ctx.db.scalars(select(ProjectDocument).where(ProjectDocument.project_id == ctx.project_id,
                                                          ProjectDocument.doc_type == "quotation")):
        if d.id in linked or (word and word[0] not in f"{d.title} {d.content_text}".lower()):
            continue
        terms = commercial(d.content_text)
        quotes.append({"id": d.id, "vendor_id": None, "vendor": d.title.split(" ")[0] if d.title else "Unknown",
                       "package": package or "", "reference": terms["reference"] or d.filename,
                       "amount": terms["price"], "currency": terms["currency"] or "USD",
                       "lead_time_weeks": terms["lead_time_weeks"], "valid_until": None, "document_id": d.id,
                       "uploaded_bid": True})
    return quotes


class ProcurementAgent(Specialist):
    key = "procurement"
    name = "Procurement Agent"
    purpose = "Analyses supplier quotations, compares prices, checks procurement requirements and prepares purchase recommendations."
    capabilities = ["Compare quotations", "Check offers against specifications", "Track purchase orders",
                    "Review delivery dates", "Prepare purchase recommendations"]

    def skill_review_delivery_status(self, ctx: StepContext) -> SpecialistResult:
        ctx.tools.run("read_purchase_orders")
        rows = ctx.tools.run("read_delivery_records")["deliveries"]
        ranges = ctx.tools.run("forecast_deliveries")["forecasts"]  # Phase 6: a range, not one date
        for r in rows:
            if r["id"] in ranges:
                r["forecast"] = ranges[r["id"]]
        delayed = [r for r in rows if r["slip_days"] > 0 and r["status"] != "delivered"]
        return SpecialistResult(
            summary=(f"Checked {len(rows)} deliveries: {len(delayed)} delayed "
                     f"({', '.join(d['item'] + ' +' + str(d['slip_days']) + ' d' for d in delayed)})."
                     if delayed else f"Checked {len(rows)} deliveries: none are delayed."),
            findings=[{"label": f"{d['item']} ({d['po_number']})",
                       "detail": f"Planned {d['planned_date']}, now {d['revised_date']} (+{d['slip_days']} days) · "
                                 f"{d['vendor']}. {d['notes']}" + (
                                     f" Forecast: likely by {d['forecast']['p50']} (P50), plan for "
                                     f"{d['forecast']['p80']} (P80) - {d['forecast']['drivers'][0]}"
                                     if d.get("forecast") else ""),
                       "vendor_id": d["vendor_id"]} for d in delayed],
            evidence=[ev("delivery", d["id"], f"Delivery record {d['po_number']} – {d['item']}", "Delivery records")
                      for d in delayed],
            assumptions=["Revised dates are the latest dates recorded from vendors.",
                         "Forecast ranges use each vendor's past deliveries (synthetic in the demo)."],
            data={"delayed": delayed, "deliveries": rows},
        )

    def skill_compare_quotations(self, ctx: StepContext) -> SpecialistResult:
        package = ctx.params.get("package")
        quotes = _bids(ctx, package)
        spec = ctx.prior.get("check_technical_specs", {})
        reqs = spec.get("requirements", [])
        if not quotes:
            return SpecialistResult(status="partial", summary="No quotations were found for this package.",
                                    missing_information=["Supplier quotations"], 
                                    data={"comparison": [], "requirements": reqs})
        comparison, missing, findings, evidence, conflicts, dropped_all = [], [], [], [], [], []
        for q in quotes:
            who = f"{q['vendor']} ({q['reference']})"
            if q.get("document_id"):
                bid = ctx.tools.run("read_document", document_id=q["document_id"])
                offers, xc, dropped = _offers(ctx, bid["text"], reqs, who)
                conflicts += xc
                dropped_all += [f"{who}: {d}" for d in dropped]
            else:
                bid, offers = None, {}
                missing.append(f"{who}: the quotation document itself (only a summary record exists)")
            checks = []
            for r in reqs:
                o = offers.get(r["key"])
                verdict = check(r, o)
                checks.append({"requirement": r["label"], "key": r["key"], "required": describe(r),
                               "offered": None if o is None else f"{o['value']:g} {o.get('unit', '')}".strip()
                               if isinstance(o["value"], float) else str(o["value"]),
                               "result": verdict["result"], "reason": verdict["reason"],
                               "quote": o and o["quote"], "page": o and o["page"]})
                if verdict["result"] == "unknown":
                    missing.append(f"{who}: {r['label']} not stated")
                if o and bid:
                    evidence.append(evidence_ref("document", q["document_id"], f"{who}: {r['label']}",
                                                 bid["filename"], page=o["page"], quote=o["quote"], grounded=True))
            fails = [c for c in checks if c["result"] == "fail"]
            unknown = [c for c in checks if c["result"] == "unknown"]
            comparison.append({**q, "checks": checks, "fails": len(fails), "unknowns": len(unknown),
                               "compliant": bool(reqs) and not fails and not unknown})
            price = money(q["amount"], q["currency"]) if q.get("amount") is not None else "price not stated"
            findings.append({
                "label": f"{q['vendor']} – {q['reference']} – {price}",
                "detail": (f"Meets all {len(checks)} requirements" if not fails and not unknown else
                           f"{len(fails)} not met ({', '.join(c['requirement'] for c in fails) or 'none'}); "
                           f"{len(unknown)} unknown") + (f" · lead time {q['lead_time_weeks']:g} weeks"
                                                         if q.get("lead_time_weeks") is not None else ""),
            })
            if not q.get("uploaded_bid"):
                evidence.append(ev("quotation", q["id"], who, "Quotation records"))
        expiring = [q for q in quotes if q.get("valid_until")
                    and (date.fromisoformat(q["valid_until"]) - clock.today(ctx.db)).days <= 30]
        return SpecialistResult(
            summary=f"Compared {len(quotes)} quotations against {len(reqs)} requirements, reading each offered value "
                    f"from the bid document: {sum(c['compliant'] for c in comparison)} fully compliant.",
            findings=findings + [{"label": "Dropped", "detail": f"AI reading not used: {d}"} for d in dropped_all],
            evidence=evidence, conflicts=conflicts,
            assumptions=["Values not stated in a quotation are treated as unknown, not as compliant.",
                         "Offered values were read from the bid documents; each is quoted with its page."],
            missing_information=missing if reqs else ["Specification requirements to compare against"],
            recommendations=[f"{q['vendor']} quotation {q['reference']} expires on {q['valid_until']}." for q in expiring],
            data={"comparison": comparison, "requirements": reqs, "needs_human": bool(conflicts),
                  "dropped_citations": dropped_all},
        )

    def skill_purchase_recommendation(self, ctx: StepContext) -> SpecialistResult:
        """Choose one offer: it must meet the specification, fit the budget and - if dates were checked -
        arrive in time. Anything excluded says WHY. Disagreements are surfaced, never smoothed over."""
        comparison = ctx.prior.get("compare_quotations", {}).get("comparison", [])
        requirements = ctx.prior.get("compare_quotations", {}).get("requirements", [])
        lead = {b["quotation_id"]: b for b in ctx.prior.get("check_lead_times", {}).get("bids", [])}
        if not comparison:
            return SpecialistResult(status="partial", summary="No comparison available, so no recommendation was made.",
                                    missing_information=["Quotation comparison"], 
                                    data={"recommended_quotation_id": None, "excluded": [], "flags": []})

        def price(c: dict) -> float:  # an unpriced bid is never "the cheapest"
            return c["amount"] if c.get("amount") is not None else float("inf")

        budget, currency, budget_source = _budget(ctx.params, requirements)
        conflicts, recs, flags, excluded, candidates, assumptions = [], [], [], [], [], []
        if budget:
            assumptions.append(f"Budget {currency} {budget:,.0f}, from {budget_source}.")
        v = ctx.params.get("voltage_v")
        spec_v = next((r for r in requirements if r.get("dimension") == "voltage" and r.get("base")), None)
        if v and spec_v and abs(float(spec_v["base"]) - float(v)) > 1e-6:
            conflicts.append(f"Your request says {float(v):g} V, but the specification says {float(spec_v['base']):g} V "
                             f"(p.{spec_v['page']}: \"{spec_v['quote']}\"). Amber compared the offers with the "
                             "specification. Please confirm which voltage is right before ordering.")
        for c in comparison:
            why = []
            if budget and c.get("amount") is not None:
                if (c.get("currency") or "USD") != currency:
                    flags.append(f"{c['vendor']} ({c['reference']}) is priced in {c.get('currency')}, the budget in "
                                 f"{currency}: Amber does not assume an exchange rate.")
                elif c["amount"] > budget:
                    why.append(f"{_price_text(c)} is over your budget of {currency} {budget:,.0f}")
            if not c["compliant"]:
                why.append(f"does not meet the specification ({c['fails']} not met, {c['unknowns']} unknown)")
            if why:
                excluded.append({"id": c["id"], "vendor": c["vendor"], "reference": c["reference"],
                                 "reason": "; ".join(why)})
            else:
                candidates.append(c)

        def timing(c: dict) -> int:  # prefer offers that arrive in time; unknown/disputed next; late last
            return {"meets": 0, "unknown": 1, "disputed": 1, "misses": 2}[lead.get(c["id"], {}).get("verdict", "unknown")]

        candidates.sort(key=lambda c: (timing(c), price(c)))
        cheapest = min(comparison, key=price)
        if candidates:
            best = candidates[0]
            if best["id"] != cheapest["id"] and cheapest.get("amount") is not None:
                conflicts.append(
                    f"Lowest price ({cheapest['vendor']}, {_price_text(cheapest)}) is not the recommendation: "
                    + next((e["reason"] for e in excluded if e["id"] == cheapest["id"]), "it may arrive too late")
                    + f". The recommended offer is {best['vendor']} at {_price_text(best)}. "
                      "Amber did not choose on price alone.")
            t = lead.get(best["id"], {})
            if t.get("verdict") == "misses":
                flags.append(f"{best['vendor']} ({best['reference']}) is likely to miss the delivery date "
                             f"(see 'Check delivery dates').")
            elif t.get("verdict") == "disputed":
                flags.append(f"{best['vendor']} ({best['reference']}): the two lead-time specialists disagree about "
                              "its delivery date. Please confirm it with the supplier before ordering.")
            summary = (f"Recommend {best['vendor']} ({best['reference']}) at {_price_text(best)}, "
                       f"lead time {best.get('lead_time_weeks') or '?'} weeks - it meets every specification "
                       "requirement" + (" and the budget" if budget else "") + ".")
            recs = [summary, *flags, "Confirm the quotation validity date before placing the order.",
                    "No purchase order has been placed. Placing one needs your approval."]
            status = "completed"
        else:
            best = None
            summary = ("No quotation meets the specification" + (" within the budget" if budget else "")
                       + ". Amber recommends asking suppliers to clarify before deciding.")
            recs = [f"{e['vendor']} ({e['reference']}): {e['reason']}." for e in excluded]
            status = "partial"
        return SpecialistResult(
            status=status, summary=summary,
            findings=[{"label": f"{c['vendor']} {c['reference']}",
                       "detail": f"{_price_text(c)} · {'compliant' if c['compliant'] else 'not compliant'}"
                                 + next((f" · excluded: {e['reason']}" for e in excluded if e["id"] == c["id"]), "")
                                 + (f" · delivery: {lead[c['id']]['verdict']}" if c["id"] in lead else "")}
                      for c in comparison],
            evidence=[ev("quotation", c["id"], f"{c['vendor']} {c['reference']}", "Quotation") for c in comparison
                      if not c.get("uploaded_bid")],
            conflicts=conflicts, recommendations=recs, assumptions=assumptions,
            data={"recommended_quotation_id": best["id"] if best else None,
                  "recommended": best and {k: best.get(k) for k in ("id", "vendor", "vendor_id", "reference", "amount",
                                                                    "currency", "document_id", "lead_time_weeks",
                                                                    "uploaded_bid")},
                  "excluded": excluded, "flags": flags, "budget": budget, "currency": currency,
                  "budget_source": budget_source, "needs_human": bool(flags or conflicts)},
        )

    def skill_draft_purchase_order(self, ctx: StepContext) -> SpecialistResult:
        """Re-entrant and approval-gated, like the record updates:
        1st run -> proposes the PO and waits.  After your decision -> places it once, or nothing."""
        rec = ctx.prior.get("purchase_recommendation", {})
        best = rec.get("recommended")
        if not best:
            if not ctx.prior.get("compare_quotations", {}).get("comparison"):  # say what REALLY happened
                return SpecialistResult(
                    status="partial", summary="No purchase order was drafted: no offers were found and compared "
                                              "for this package, so Amber cannot say whether any would fit.",
                    missing_information=["Quotations for this package"],
                    data={"purchase_order": None, "needs_human": True})
            return SpecialistResult(status="partial",
                                    summary="No purchase order was drafted: no offer meets the specification and budget.",
                                    missing_information=["An offer that meets the specification and the budget"],
                                    data={"purchase_order": None, "needs_human": True})
        key = f"{ctx.job.id}:purchase_order:{best['id']}"
        approval = _latest_po_approval(ctx, key)  # a price change creates a new revision (key:r2, r3...)
        who = f"{best['vendor']} ({best['reference']})"
        if approval is None:
            return self._propose_po(ctx, rec, best, key, who)
        if approval.status == "pending":
            return SpecialistResult(status="waiting_approval", 
                                    summary=f"Waiting for your approval before ordering from {who}.")
        if approval.status == "rejected":
            return SpecialistResult(summary=f"You rejected the purchase order, so it was not placed with {who}.",
                                    data={"purchase_order": None})
        pc = approval.proposed_changes
        if approval.status == "approved":  # not ordered yet: is the price still the one the person approved?
            changed = self._price_changed(ctx, approval, rec, best, key, who)
            if changed:
                return changed
        out = ctx.tools.run("issue_purchase_order", idempotency_key=approval.idempotency_key, vendor_id=pc["vendor_id"],
                            description=pc["description"], amount=pc["amount"], currency=pc["currency"],
                            budget=pc.get("budget"), reference=pc["reference"])
        if approval.status == "approved":
            approval.status, approval.executed_at = "executed", utcnow()
        return SpecialistResult(
            summary=f"Placed purchase order {out['po_number']} with {who} for {_price_text(pc)} after your approval.",
            findings=[{"label": out["po_number"], "detail": f"{who} · {_price_text(pc)} · issued today"}],
            evidence=[ev("purchase_order", out["purchase_order_id"], out["po_number"], "Purchase orders")],
            data={"purchase_order": {k: out[k] for k in ("purchase_order_id", "po_number", "amount",
                                                                         "currency")}})

    def _price_changed(self, ctx: StepContext, approval: ApprovalRequest, rec: dict, best: dict, key: str,
                       who: str) -> SpecialistResult | None:
        """Phase 6: the supplier changed the price after the quote. Never order at a price nobody approved:
        the approval is superseded, the recommendation is marked out of date, and the person is asked again."""
        pc = approval.proposed_changes
        q = ctx.db.get(Quotation, pc.get("quotation_id") or "")
        if q is None or q.amount == pc["amount"]:
            return None
        old, new, cur = pc["amount"], q.amount, pc.get("currency") or "USD"
        change = {"quotation_id": q.id, "old": old, "new": new}
        approval.status = "superseded"
        msg = (f"{who} changed the price after the quote: {cur} {old:,.0f} -> {cur} {new:,.0f}. "
               "You approved the old price, so Amber did not order.")
        add_event(ctx.db, ctx.job.id, "price_changed", msg, ctx.step.id, change)
        for s in ctx.job.steps:  # the recommendation was made at the old price
            if s.skill == "purchase_recommendation" and s.result_data:
                rd = dict(s.result_data)
                rd["data"] = {**rd.get("data", {}), "out_of_date": True, "price_change": change}
                s.result_data = rd
        budget = pc.get("budget")
        if budget and new > budget:
            return SpecialistResult(
                status="partial",
                summary=msg + f" The new price is over the budget of {cur} {budget:,.0f}, so no new order was "
                              "drafted. Nothing was ordered.",
                missing_information=["A price within the budget, or a decision to change the budget"],
                recommendations=[f"Ask {best['vendor']} to hold the quoted price, or compare the other offers again."],
                data={"purchase_order": None, "needs_human": True, "price_change": change})
        revision = 1 + sum(1 for _ in ctx.db.scalars(select(ApprovalRequest.id).where(
            ApprovalRequest.job_id == ctx.job.id, ApprovalRequest.action_type == "place_purchase_order")))
        return self._propose_po(ctx, rec, {**best, "amount": new}, f"{key}:r{revision}", who,
                                extra_warnings=[f"The price changed after the quote ({cur} {old:,.0f} -> "
                                                f"{cur} {new:,.0f}). The recommendation was made at the old price."])

    def _propose_po(self, ctx: StepContext, rec: dict, best: dict, key: str, who: str,
                    extra_warnings: list[str] | None = None) -> SpecialistResult:
        lead = next((b for b in ctx.prior.get("check_lead_times", {}).get("bids", [])
                     if b["quotation_id"] == best["id"]), {})
        hist = lead.get("estimates", {}).get("leadtime_history", {})
        budget = rec.get("budget")
        evidence = [] if not best.get("document_id") else _bid_citations(ctx, best)
        if not best.get("uploaded_bid"):
            evidence.append(ev("quotation", best["id"], who, "Quotation records"))
        warnings = [*(extra_warnings or []), *rec.get("flags", [])]
        for cid in [lead.get("conflict_id")] if lead.get("conflict_id") else []:
            c = ctx.db.get(SpecialistConflict, cid)
            warnings.append(f"Specialists disagreed about the delivery date: {c.tie_break.get('finding', '')} "
                            f"(bid p.{c.tie_break.get('page')}: \"{c.tie_break.get('quote')}\"). {c.outcome}")
        lines = [f"Supplier: {who}", f"Amount: {_price_text(best)}"
                 + (f" (budget {rec.get('currency')} {budget:,.0f})" if budget else ""),
                 f"Expected delivery: {hist['likely']} (range {hist['earliest']} to {hist['latest']})"
                 if "likely" in hist else "Expected delivery: not checked"]
        return SpecialistResult(
            status="waiting_approval", 
            summary=f"Prepared a purchase order for {who} at {_price_text(best)}. It needs your approval: "
                    "Amber will not order anything without it." + (" Please read the warnings first." if warnings else ""),
            findings=[{"label": line.split(":")[0], "detail": line.split(":", 1)[1].strip()} for line in lines]
                     + [{"label": "Warning", "detail": w} for w in warnings],
            data={"approval_requests": [{
                "action_type": "place_purchase_order", "title": f"Place purchase order with {who}",
                "description": "Order the package from the recommended supplier."
                               + ("\n\nWarnings:\n- " + "\n- ".join(warnings) if warnings else ""),
                "reason": rec.get("budget_source") and f"Meets the specification and the budget ({rec['budget_source']})."
                          or "Meets the specification.",
                "target": best["vendor"], "is_irreversible": True,
                "proposed_changes": {"vendor": best["vendor"], "vendor_id": best.get("vendor_id"),
                                     "reference": best["reference"], "quotation_id": best["id"],
                                     "description": f"{(ctx.params.get('package') or 'Package').title()} package",
                                     "amount": best["amount"], "currency": best.get("currency") or "USD",
                                     "budget": budget, "order_by": ctx.params.get("order_by"),
                                     "expected_delivery": hist.get("likely"), "warnings": warnings,
                                     "summary": lines + [f"Warning: {w}" for w in warnings]},
                "evidence": evidence, "idempotency_key": key,
            }]},
        )


def _latest_po_approval(ctx: StepContext, key: str) -> ApprovalRequest | None:
    """The newest purchase-order approval of this job for this offer (key, or a revision key:rN)."""
    return ctx.db.scalars(select(ApprovalRequest).where(
        ApprovalRequest.job_id == ctx.job.id,
        (ApprovalRequest.idempotency_key == key) | ApprovalRequest.idempotency_key.like(f"{key}:r%"))
        .order_by(ApprovalRequest.created_at.desc())).first()
