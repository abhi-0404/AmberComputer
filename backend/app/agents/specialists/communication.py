from datetime import date

from sqlalchemy import select

from app.models.common import utcnow
from app import clock
from app.agents.specialists.base import Specialist, ev
from app.agents.types import SpecialistResult, StepContext
from app.citations import evidence as evidence_ref
from app.extraction.replies import APPLY_AT, ai_read_reply, read_reply
from app.models import ApprovalRequest, DeliveryRecord, EmailMessage, ExternalResponse, Submittal, Vendor
from app.services.journal import add_event, log_activity
from app.simulation.service import schedule_wait


def _named_in_request(ctx: StepContext) -> dict | None:
    """Vendors and record numbers the request NAMES ("Email Voltline about PO-1004"), or None if it names none.
    A vendor is named by its full name or its first word ("Voltline"); a PO or submittal number names its vendor."""
    import re

    from app.models import PurchaseOrder

    text = ctx.job.instruction
    vendors, refs = set(), set()
    for v in ctx.db.scalars(select(Vendor).where(Vendor.project_id == ctx.job.project_id)):
        first = v.name.split()[0]
        if re.search(rf"\b({re.escape(v.name)}|{re.escape(first)})\b", text, re.I):
            vendors.add(v.id)
    for ref in {r.upper() for r in re.findall(r"\b(?:PO|SUB)-\d+\b", text, re.I)}:
        refs.add(ref)
        po = ctx.db.scalars(select(PurchaseOrder).where(PurchaseOrder.project_id == ctx.job.project_id,
                                                        PurchaseOrder.po_number == ref)).first()
        sub = ctx.db.scalars(select(Submittal).where(Submittal.project_id == ctx.job.project_id,
                                                     Submittal.number == ref)).first()
        vendors |= {x.vendor_id for x in (po, sub) if x is not None and x.vendor_id}
    return {"vendors": vendors, "refs": refs} if vendors else None


def _asked_items(ctx: StepContext, approval: ApprovalRequest | None) -> list[dict]:
    """The items Amber asked this vendor about - the ONLY records its reply may change."""
    out = []
    for it in ((approval.proposed_changes or {}).get("items", []) if approval else []):
        if it["kind"] == "submittal" and (s := ctx.db.get(Submittal, it["id"])):
            out.append({"kind": "submittal", "id": s.id, "ref": s.number, "name": s.title, "field": "committed_date",
                        "old": s.committed_date.isoformat() if getattr(s, "committed_date", None) else None})
        elif it["kind"] == "delivery" and (d := ctx.db.get(DeliveryRecord, it["id"])):
            old = d.revised_date or d.planned_date
            out.append({"kind": "delivery", "id": d.id, "ref": d.purchase_order.po_number, "name": d.item,
                        "field": "revised_date", "old": old.isoformat()})
    return out


def _read_one_reply(ctx: StepContext, w: ExternalResponse) -> dict:
    """Read one vendor reply email. Checks the SENDER first: a reply from anyone other than the vendor
    we wrote to is never applied (it could move another vendor's order)."""
    from app.ai.providers import ProviderError

    msg = ctx.db.get(EmailMessage, w.payload.get("message_id"))
    vendor = ctx.db.get(Vendor, w.vendor_id) if w.vendor_id else None
    out = {"message_id": msg.id if msg else None, "vendor": w.payload.get("vendor"), "parsed": None, "blocked": None,
           "reader": "rules"}
    if msg is None:
        out["blocked"] = "The reply email could not be found, so nothing was changed."
        return out
    if vendor is None or msg.vendor_id != vendor.id or msg.from_addr.lower() != (vendor.contact_email or "").lower():
        out["blocked"] = (f"A reply on this thread came from {msg.from_addr}, not from "
                          f"{vendor.contact_email if vendor else 'the vendor we wrote to'}. It was not applied to any "
                          "record - please check who sent it.")
        return out
    approval = ctx.db.get(ApprovalRequest, w.approval_id) if w.approval_id else None
    items = _asked_items(ctx, approval)
    today = clock.today(ctx.db)
    parsed = None
    if ctx.llm:
        try:
            parsed, out["reader"] = ai_read_reply(ctx.llm, msg.body, items, today), "ai"
        except ProviderError as e:
            log_activity(ctx.db, job_id=ctx.job.id, step_id=ctx.step.id, category="error", status="info",
                         action="AI reply reader unavailable - used the rules reader", error_details=str(e))
    parsed = parsed or read_reply(msg.body, items, today)
    for it in parsed["items"]:
        it["old"] = next((x.get("old") for x in items if x["id"] == it["id"]), None)
    out["parsed"] = parsed
    log_activity(ctx.db, job_id=ctx.job.id, step_id=ctx.step.id, category="read", specialist="communication",
                 action=f"Read the reply from {out['vendor']} ({out['reader']} reader)",
                 output_summary=f"{len(parsed['items'])} dated item(s); uncertainty {parsed['uncertainty']}; "
                                f"needs a person: {parsed['needs_human']}")
    return out


class CommunicationAgent(Specialist):
    key = "communication"
    name = "Communication Agent"
    purpose = "Finds relevant vendor communication, prepares emails and tracks replies."
    capabilities = ["Search vendor correspondence", "Identify contacts", "Prepare email drafts",
                    "Send approved emails", "Track replies"]

    # ------------------------------------------------------------------
    def skill_identify_responsible_vendors(self, ctx: StepContext) -> SpecialistResult:
        issues: dict[str, list[dict]] = {}
        for s in ctx.prior.get("find_overdue_submittals", {}).get("overdue", []):
            if s["vendor_id"]:
                issues.setdefault(s["vendor_id"], []).append(
                    {"kind": "submittal", "id": s["id"], "ref": s["number"], "text": f"{s['number']} {s['title']} - "
                                                                      f"{s['days_overdue']} days overdue (due {s['required_by']})"})
        for d in ctx.prior.get("review_delivery_status", {}).get("delayed", []):
            issues.setdefault(d["vendor_id"], []).append(
                {"kind": "delivery", "id": d["id"], "ref": d["po_number"], "text": f"{d['po_number']} {d['item']} - delivery moved "
                                                                    f"from {d['planned_date']} to {d['revised_date']}"})
        scope = _named_in_request(ctx)
        if scope:  # you said WHO (or WHICH record): contact only them (found by AmberBench, Phase 7)
            issues = {v: [i for i in items if not scope["refs"] or i["ref"] in scope["refs"]]
                      for v, items in issues.items() if v in scope["vendors"]}
            issues = {v: items for v, items in issues.items() if items}
        if not issues:
            return SpecialistResult(summary="No issues were found, so no vendors need to be contacted.",
                                    data={"vendors": []})
        vendors = ctx.tools.run("get_vendors", vendor_ids=list(issues))["vendors"]
        out, evidence, missing = [], [], []
        for v in vendors:
            msgs = ctx.tools.run("search_emails", vendor_id=v["id"])["messages"]
            last = msgs[0] if msgs else None
            out.append({**v, "issues": issues[v["id"]], "last_contact": last})
            evidence.append(ev("vendor", v["id"], v["name"], "Vendor records"))
            if last:
                evidence.append(ev("email", last["id"], f"Latest email: {last['subject']}", "Mailbox (mock)"))
            if not v["contact_email"]:
                missing.append(f"Email address for {v['name']}")
        return SpecialistResult(
            summary=f"{len(out)} vendor(s) are responsible for {sum(len(i) for i in issues.values())} open item(s).",
            findings=[{"label": v["name"], "detail": f"{len(v['issues'])} item(s) · {v['contact_name']} <{v['contact_email']}>"
                       + (f" · last email {v['last_contact']['sent_at'][:10]}" if v["last_contact"] else " · no emails on file")}
                      for v in out],
            evidence=evidence, missing_information=missing, data={"vendors": out},
        )

    # ------------------------------------------------------------------
    def skill_draft_vendor_emails(self, ctx: StepContext) -> SpecialistResult:
        vendors = [v for v in ctx.prior.get("identify_responsible_vendors", {}).get("vendors", []) if v["contact_email"]]
        drafts, proposals = [], []
        for v in vendors:
            lines = "\n".join(f"  • {i['text']}" for i in v["issues"])
            subject = f"Project Alpha - action needed on {len(v['issues'])} open item(s)"
            body = (f"Dear {v['contact_name'] or v['name']},\n\n"
                    f"Our records show the following items for {v['name']} need attention:\n{lines}\n\n"
                    "Please reply by the end of this week with a firm date for each item, or let us know "
                    "if any of this information is incorrect.\n\nKind regards,\nProject Manager, Project Alpha")
            draft = ctx.tools.run("draft_email", to=v["contact_email"], subject=subject, body=body)["draft"]
            drafts.append({**draft, "vendor_id": v["id"], "vendor": v["name"]})
            proposals.append({
                "action_type": "send_email",
                "title": f"Send follow-up email to {v['name']}",
                "description": f"Email {v['contact_name']} at {v['name']} about {len(v['issues'])} open item(s).",
                "reason": "These items are late. A written follow-up asks the vendor for a firm date and creates a "
                          "record of the request.",
                "target": v["contact_email"],
                "proposed_changes": {"to": v["contact_email"], "subject": subject, "body": body, "vendor_id": v["id"],
                                     "thread_id": (v.get("last_contact") or {}).get("thread_id"),
                                     "items": [{"kind": i["kind"], "id": i["id"], "ref": i["ref"]} for i in v["issues"]]},
                "evidence": [ev("vendor", v["id"], v["name"], "Vendor records")]
                            + [{"type": i["kind"], "id": i["ref"], "label": i["text"], "source": "Job findings"}
                               for i in v["issues"]],
                "idempotency_key": f"{ctx.job.id}:send_email:{v['id']}",
            })
        return SpecialistResult(
            summary=f"Prepared {len(drafts)} follow-up email(s). Nothing has been sent - each needs your approval."
                    if drafts else "No emails were needed.",
            findings=[{"label": f"To {d['vendor']}", "detail": d["subject"]} for d in drafts],
            evidence=[ev("vendor", d["vendor_id"], d["vendor"], "Vendor records") for d in drafts],
            data={"drafts": drafts, "approval_requests": proposals},
        )

    # ------------------------------------------------------------------
    def skill_send_approved_emails(self, ctx: StepContext) -> SpecialistResult:
        """Backend-side approval check: only rows whose status in the DATABASE is
        'approved' are sent - a button in the browser cannot bypass this."""
        approvals = list(ctx.db.scalars(select(ApprovalRequest).where(
            ApprovalRequest.job_id == ctx.job.id, ApprovalRequest.action_type == "send_email")))
        pending = [a for a in approvals if a.status == "pending"]
        if pending:
            return SpecialistResult(
                status="waiting_approval",
                summary=f"Waiting for your approval on {len(pending)} email(s) before anything is sent.",
                findings=[{"label": a.title, "detail": "Waiting for approval"} for a in pending],
                data={"pending_approval_ids": [a.id for a in pending]})
        sent, skipped = [], []
        for a in approvals:
            if a.status == "rejected":
                skipped.append(a)
                continue
            if a.status in ("approved", "executed"):
                pc = a.proposed_changes
                out = ctx.tools.run("send_email", idempotency_key=a.idempotency_key, to=pc["to"], subject=pc["subject"],
                                    body=pc["body"], vendor_id=pc.get("vendor_id"), thread_id=pc.get("thread_id"))
                if a.status != "executed":
                    a.status, a.executed_at = "executed", utcnow()
                sent.append({"approval_id": a.id, "to": pc["to"], "message_id": out["message_id"],
                             "duplicate_prevented": out.get("_duplicate_prevented", False)})
                exists = ctx.db.scalar(select(ExternalResponse).where(ExternalResponse.approval_id == a.id))
                if not exists:
                    wait = ExternalResponse(job_id=ctx.job.id, step_id=ctx.step.id, approval_id=a.id,
                                            vendor_id=pc.get("vendor_id"), source="vendor_email",
                                            waiting_for=f"A reply from {pc['to']}", is_simulated=True)
                    schedule_wait(ctx.db, wait)  # demo: decides when this vendor will reply
                    ctx.db.add(wait)
        ctx.db.flush()
        return SpecialistResult(
            summary=f"Sent {len(sent)} approved email(s) (simulated mailbox)"
                    + (f"; {len(skipped)} rejected email(s) were not sent." if skipped else "."),
            findings=[{"label": f"Sent to {s['to']}", "detail": "Simulated send - mock mailbox"} for s in sent]
                     + [{"label": a.title, "detail": "Rejected - not sent"} for a in skipped],
            evidence=[ev("email", s["message_id"], f"Outbound email to {s['to']}", "Mailbox (mock)") for s in sent],
            assumptions=["The mailbox is a mock integration; no real email left the system."],
            data={"sent": sent, "rejected": [a.id for a in skipped]},
        )

    # ------------------------------------------------------------------
    def skill_track_vendor_replies(self, ctx: StepContext) -> SpecialistResult:
        """Re-entrant: each run re-checks the database for replies that have arrived."""
        waits = list(ctx.db.scalars(select(ExternalResponse).where(
            ExternalResponse.job_id == ctx.job.id, ExternalResponse.source == "vendor_email")))
        if not waits:
            return SpecialistResult(summary="No emails were sent, so there are no replies to track.",
                                    data={"replies": []})
        open_ = [w for w in waits if w.status == "waiting"]
        received = [w for w in waits if w.status == "received"]
        silent = [w for w in waits if w.status == "timed_out"]
        findings = ([{"label": w.payload.get("vendor", "Vendor"), "detail": w.payload["summary"]} for w in received]
                    + [{"label": w.payload.get("vendor", "Vendor"), "detail": w.payload["summary"]} for w in silent])
        if open_:
            return SpecialistResult(
                status="waiting_response",
                summary=f"Waiting for {len(open_)} vendor repl{'y' if len(open_) == 1 else 'ies'} "
                        f"({len(received)} received so far).",
                findings=findings + [{"label": w.waiting_for, "detail": "Still waiting"} for w in open_],
                data={"waiting": [w.id for w in open_]})

        # Everything answered (or timed out): READ each reply and decide what it really commits to
        updates, findings, evidence, conflicts, recs, readings = [], [], [], [], [], []
        for w in received:
            reading = _read_one_reply(ctx, w)
            readings.append(reading)
            vendor = w.payload["vendor"]
            if reading["blocked"]:
                conflicts.append(reading["blocked"])
                findings.append({"label": vendor, "detail": reading["blocked"]})
                continue
            parsed = reading["parsed"]
            for it in parsed["items"]:
                quote = it["quote"]
                for q in it.get("quotes") or [quote]:  # one citation per sentence: each must be in the email as-is
                    evidence.append(evidence_ref("email", reading["message_id"], f"Reply from {vendor}: {it['ref']}",
                                                 "Mailbox (mock)", quote=q, grounded=True))
                when = it["date"] if it["earliest"] == it["latest"] else f"{it['earliest']} to {it['latest']}"
                firm = it["confidence"] >= APPLY_AT and not it["reasons"]
                findings.append({"label": f"{vendor}: {it['ref']}",
                                 "detail": f"{'Firm' if firm else it['certainty'].capitalize()} date {when} "
                                           f"(confidence {it['confidence']:.0%}) - \"{quote}\""})
                if firm:
                    updates.append({"record_type": it["kind"], "record_id": it["id"], "ref": it["ref"],
                                    "field": it["field"], "old": it.get("old"), "new": it["date"], "source": vendor,
                                    "message_id": reading["message_id"], "quote": quote,
                                    "confidence": it["confidence"]})
                else:
                    recs.append(f"Ask {vendor} to confirm a firm date for {it['ref']} - they wrote \"{quote}\" "
                                f"({'; '.join(it['reasons'])}). Amber did not change the record.")
            conflicts += [f"{vendor} - {c}" for c in parsed["conflicts"]]
            if parsed["injection"]:
                conflicts.append(f"{vendor}'s reply contains text that tries to give instructions "
                                 f"(\"{parsed['injection_text'][0][:120]}\"). It was treated as data and ignored.")
            for s in parsed["unassigned"]:
                recs.append(f"{vendor} gave a date without saying which item it is for (\"{s[:120]}\"). Please check.")
            if not parsed["items"]:
                findings.append({"label": vendor, "detail": "Replied, but gave no date for the items we asked about."})
        findings += [{"label": w.payload.get("vendor", "Vendor"), "detail": w.payload["summary"]} for w in silent]
        recs += [f"No reply from {w.payload['vendor']} - call {w.payload.get('contact') or 'them'}"
                 + (f" on {w.payload['phone']}" if w.payload.get("phone") else "") + "." for w in silent]
        uncertain = sum(1 for r in readings if r["parsed"] for i in r["parsed"]["items"]
                        if i["confidence"] < APPLY_AT or i["reasons"])
        needs_human = bool(conflicts or uncertain or any(r["parsed"] and r["parsed"]["unassigned"] for r in readings))
        if needs_human:
            add_event(ctx.db, ctx.job.id, "needs_human",
                      f"Some vendor replies are vague or conflicting ({uncertain} uncertain date(s), "
                      f"{len(conflicts)} issue(s)). Amber did not change those records and asks you to confirm.",
                      ctx.step.id)
        return SpecialistResult(
            summary=f"{len(received)} vendor(s) replied" + (f"; {len(silent)} did not reply in time." if silent else ".")
                    + f" Amber read each reply: {len(updates)} firm date(s) can update project records"
                    + (f"; {uncertain} vague or conflicting date(s) need a person to confirm." if uncertain else "."),
            findings=findings, evidence=evidence, conflicts=conflicts,
            missing_information=[f"Reply from {w.payload['vendor']}" for w in silent],
            assumptions=["Vendor replies come from the simulated mailbox.",
                         "Only firm dates are proposed as record updates; vague ones are sent to a person."],
            recommendations=recs,
            data={"replies": [{k: v for k, v in w.payload.items() if k != "simulator_truth"} for w in received],
                  "readings": [{k: v for k, v in r.items()} for r in readings], "record_updates": updates,
                  "needs_human": needs_human, "uncertain_items": uncertain,
                  "delivery_changed": any(u["record_type"] == "delivery" for u in updates)},
        )
