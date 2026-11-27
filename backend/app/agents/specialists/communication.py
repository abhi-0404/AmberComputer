from sqlalchemy import select

from app.agents.specialists.base import Specialist, ev
from app.agents.types import SpecialistResult, StepContext
from app.models import ApprovalRequest, ExternalResponse
from app.models.common import utcnow
from app.simulation.service import schedule_wait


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
        if not issues:
            return SpecialistResult(summary="No issues were found, so no vendors need to be contacted.", confidence=0.9,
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
            evidence=evidence, missing_information=missing, confidence=0.9, data={"vendors": out},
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
            confidence=0.9, data={"drafts": drafts, "approval_requests": proposals},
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
                confidence=1.0, data={"pending_approval_ids": [a.id for a in pending]})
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
            confidence=1.0, data={"sent": sent, "rejected": [a.id for a in skipped]},
        )

    # ------------------------------------------------------------------
    def skill_track_vendor_replies(self, ctx: StepContext) -> SpecialistResult:
        """Re-entrant: each run re-checks the database for replies that have arrived."""
        waits = list(ctx.db.scalars(select(ExternalResponse).where(
            ExternalResponse.job_id == ctx.job.id, ExternalResponse.source == "vendor_email")))
        if not waits:
            return SpecialistResult(summary="No emails were sent, so there are no replies to track.", confidence=1.0)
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
                confidence=1.0, data={"waiting": [w.id for w in open_]})

        # Everything answered (or timed out): turn replies into proposed record updates
        updates = []
        for w in received:
            for c in w.payload.get("commitments", []):
                updates.append({"record_type": "submittal", "record_id": c["submittal_id"], "ref": c["number"],
                                "field": "committed_date", "new": c["date"], "source": w.payload["vendor"]})
            for d in w.payload.get("delivery_changes", []):
                updates.append({"record_type": "delivery", "record_id": d["delivery_id"], "ref": d["item"],
                                "field": "revised_date", "old": d["old"], "new": d["new"], "source": w.payload["vendor"]})
        recs = [f"No reply from {w.payload['vendor']} - call {w.payload.get('contact') or 'them'}"
                + (f" on {w.payload['phone']}" if w.payload.get("phone") else "") + "." for w in silent]
        return SpecialistResult(
            summary=f"{len(received)} vendor(s) replied" + (f"; {len(silent)} did not reply in time." if silent else ".")
                    + (f" Their replies contain {len(updates)} update(s) for project records." if updates else ""),
            findings=findings,
            evidence=[ev("email", w.payload["message_id"], f"Reply from {w.payload['vendor']}", "Mailbox (mock)")
                      for w in received],
            missing_information=[f"Reply from {w.payload['vendor']}" for w in silent],
            assumptions=["Vendor replies come from the simulated mailbox."],
            recommendations=recs, confidence=0.9,
            data={"replies": [w.payload for w in received], "record_updates": updates,
                  "delivery_changed": any(u["record_type"] == "delivery" for u in updates)},
        )
