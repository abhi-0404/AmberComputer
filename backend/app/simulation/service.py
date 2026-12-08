"""External-event simulation (demo mode only).

Real projects run over days: vendors reply late (or never), approvers are away,
delivery dates move. This service lets you fast-forward that in seconds.
Everything it creates is labelled simulated.

Functions return the IDs of jobs that may now continue; the API layer puts
them back on the worker queue.
"""
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.common import utcnow
from app import clock
from app.models import (
    ApprovalRequest, DeliveryRecord, EmailMessage, ExternalResponse, Job, Quotation, Submittal, Vendor,
)
from app.services.journal import add_event, log_activity
from app.services.notify import notify
from app.services.settings import get_section
from app.simulation.clock import get_clock
from app.simulation import events
from app.simulation.scenarios import REPLY_TIMEOUT_DAYS, VendorScenario, scenario_for
from app.tools.email import PM_ADDRESS


def _when(d: date, style: str, today: date) -> str:
    """How a vendor writes a date: '2026-12-09', '9 December 2026', or vaguely 'around the 9th'."""
    if style == "firm_iso":
        return d.isoformat()
    if style == "vague":
        if (d.year, d.month) == (today.year, today.month):
            suffix = "th" if 11 <= d.day <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(d.day % 10, "th")
            return f"around the {d.day}{suffix}"
        return f"around {d.day} {d:%B}"
    return f"{d.day} {d:%B %Y}"


def behaviour(db: Session, vendor_id: str | None) -> VendorScenario:
    """Scripted behaviour, or - with a chaos seed in Settings - a seeded surprise (Phase 6)."""
    seed = get_section(db, "simulation")["chaos_seed"]
    return scenario_for(vendor_id) if seed is None else events.vendor_behaviour(seed, vendor_id)


def schedule_wait(db: Session, ext: ExternalResponse) -> None:
    """Called when Amber starts waiting for a vendor: decide (deterministically) when they reply."""
    day = get_clock(db).day
    sc = behaviour(db, ext.vendor_id)
    ext.created_sim_day = day
    ext.reply_due_day = day + sc.reply_after_days if sc.reply_after_days is not None else None
    ext.timeout_day = day + int(get_section(db, "execution")["reply_timeout_days"] or REPLY_TIMEOUT_DAYS)


def generate_reply(db: Session, ext: ExternalResponse) -> dict:
    """Create the vendor's (simulated) reply email and record what it says."""
    vendor = db.get(Vendor, ext.vendor_id) if ext.vendor_id else None
    approval = db.get(ApprovalRequest, ext.approval_id) if ext.approval_id else None
    items = (approval.proposed_changes or {}).get("items", []) if approval else []
    sc = behaviour(db, ext.vendor_id)
    today = clock.today(db)

    # What the vendor MEANS (kept only as `simulator_truth`, for tests) and what it WRITES (free text).
    commitments, delivery_changes, lines = [], [], []
    for it in items:
        if it["kind"] == "submittal":
            s = db.get(Submittal, it["id"])
            if s:
                promised = today + timedelta(days=max(1, sc.commit_in_days))
                commitments.append({"submittal_id": s.id, "number": s.number, "date": promised.isoformat()})
                if sc.style == "vague":
                    lines.append(f"- {s.number}: we hope to resubmit {_when(promised, sc.style, today)}, depending "
                                 "on our engineer's availability.")
                else:
                    lines.append(f"- {s.number} ({s.title}): we will submit it by {_when(promised, sc.style, today)}.")
        elif it["kind"] == "delivery":
            d = db.get(DeliveryRecord, it["id"])
            if d:
                old = d.revised_date or d.planned_date
                po = d.purchase_order.po_number
                if sc.delivery_shift_days:
                    new = old + timedelta(days=sc.delivery_shift_days)
                    delivery_changes.append({"delivery_id": d.id, "item": d.item, "old": old.isoformat(),
                                             "new": new.isoformat(), "shift_days": sc.delivery_shift_days})
                    if sc.style == "vague":
                        lines.append(f"- {po} {d.item}: should ship {_when(new, sc.style, today)}, subject to the "
                                     "mill confirming our copper allocation.")
                    else:
                        lines.append(f"- {po} {d.item}: delivery is now confirmed for {_when(new, sc.style, today)} "
                                     f"(previously {_when(old, 'firm', today)}).")
                else:
                    lines.append(f"- {po} {d.item}: the delivery date of {_when(old, 'firm', today)} is confirmed.")

    lines = _twist(sc.twist, lines, commitments, delivery_changes, today)
    name = vendor.name if vendor else "The vendor"
    body = "Hello,\n\n" + (sc.note + "\n\n" if sc.note else "") + "\n".join(lines) + f"\n\nRegards,\n{name}"
    msg = EmailMessage(project_id=approval.project_id if approval else db.get(Job, ext.job_id).project_id,
                       vendor_id=ext.vendor_id, thread_id=(approval.proposed_changes.get("thread_id") if approval else None)
                       or f"thr_reply_{ext.id}", direction="inbound",
                       from_addr=_sender(vendor, sc.twist), to_addr=PM_ADDRESS,
                       subject=f"RE: {(approval.proposed_changes or {}).get('subject', 'Follow-up') if approval else 'Follow-up'}",
                       body=body, sent_at=utcnow(), is_simulated=True, is_demo=True)
    db.add(msg)
    db.flush()

    summary = f"{name} replied by email. Amber will read the reply and work out what it commits to."
    ext.status, ext.received_at = "received", utcnow()
    ext.payload = {"summary": summary, "message_id": msg.id, "vendor": name, "vendor_id": ext.vendor_id,
                   "received_sim_day": get_clock(db).day,
                   # Test-only answer key. Amber's agents NEVER read this; they read the email body.
                   "simulator_truth": {"commitments": commitments, "delivery_changes": delivery_changes,
                                       "style": sc.style, "twist": sc.twist}}

    add_event(db, ext.job_id, "vendor_replied", f"{summary} (simulated reply)", ext.step_id,
              {"external_response_id": ext.id, "message_id": msg.id})
    log_activity(db, job_id=ext.job_id, step_id=ext.step_id, action_id=ext.id, action=f"Received reply from {name}",
                 category="tool", tool_name="search_emails", output_summary=summary, is_simulated=True)
    notify(db, kind="info", title="Vendor replied", body=summary, job_id=ext.job_id)
    return ext.payload


def time_out(db: Session, ext: ExternalResponse) -> None:
    vendor = db.get(Vendor, ext.vendor_id) if ext.vendor_id else None
    who = vendor.name if vendor else "The vendor"
    days = get_clock(db).day - ext.created_sim_day
    ext.status = "timed_out"
    ext.payload = {"summary": f"No reply from {who} after {days} days.", "vendor": who, "vendor_id": ext.vendor_id,
                   "contact": vendor.contact_name if vendor else None, "phone": vendor.phone if vendor else None}
    add_event(db, ext.job_id, "vendor_no_reply",
              f"{who} has not replied after {days} days. Amber will stop waiting and flag this in the report.",
              ext.step_id)
    log_activity(db, job_id=ext.job_id, step_id=ext.step_id, action_id=ext.id, action=f"Stopped waiting for {who}",
                 category="system", status="info", output_summary=ext.payload["summary"], is_simulated=True)


def _sender(vendor: Vendor | None, twist: str) -> str:
    if vendor is None:
        return "vendor@demo"
    if twist == "wrong_sender":  # someone else at (or pretending to be) the vendor writes back
        return f"accounts@{(vendor.contact_email or 'vendor@demo').split('@')[-1]}"
    return vendor.contact_email


def _twist(twist: str, lines: list[str], commitments: list[dict], changes: list[dict], today: date) -> list[str]:
    """Seeded surprises in what the vendor WRITES (what they mean stays in simulator_truth)."""
    if twist == "partial":  # answers only the first item - or none, if only one was asked
        return lines[:1] if len(lines) > 1 else ["- We are still checking the dates and will confirm next week."]
    if twist == "contradictory" and lines:
        first = commitments[0] if commitments else changes[0] if changes else None
        if first:
            ref = first.get("number") or first.get("item", "the first item")
            other = date.fromisoformat(first.get("date") or first["new"]) + timedelta(days=9)
            return [lines[0], f"- {ref}: our logistics team now says {_when(other, 'firm', today)}.", *lines[1:]]
    return lines


def advance(db: Session, days: int) -> tuple[list[str], list[str]]:
    """Move the simulated clock forward ONE DAY AT A TIME (so each day's world events happen on their
    day), then wake whatever is due. Returns (messages, job_ids_to_continue)."""
    clock = get_clock(db)
    seed = get_section(db, "simulation")["chaos_seed"]
    happened: list[str] = []
    for _ in range(days):
        clock.day += 1
        db.flush()
        for e in events.world_events(seed, clock.day) if seed is not None else []:
            happened += apply_event(db, e)
    happened.insert(0, f"Simulated time moved forward {days} day(s) - it is now day {clock.day}.")
    more, to_continue = wake_due(db)
    return happened + more, to_continue


def wake_due(db: Session) -> tuple[list[str], list[str]]:
    """Everything whose time has come on the current simulated day: replies, timeouts, reminders."""
    day = get_clock(db).day
    happened: list[str] = []
    to_continue: set[str] = set()

    waits = db.scalars(select(ExternalResponse).where(ExternalResponse.status == "waiting")
                       .order_by(ExternalResponse.created_at)).all()
    for w in waits:
        if w.reply_due_day is not None and day >= w.reply_due_day:
            happened.append(generate_reply(db, w)["summary"])
            to_continue.add(w.job_id)
        elif w.timeout_day is not None and day >= w.timeout_day:
            time_out(db, w)
            happened.append(w.payload["summary"])
            to_continue.add(w.job_id)

    # Approver unavailable: remind once per simulated day, never act without a decision
    pending = db.scalars(select(ApprovalRequest).where(ApprovalRequest.status == "pending")).all()
    reminded_jobs: set[str] = set()
    for a in pending:
        waited = day - a.created_sim_day
        if waited > a.reminders_sent:
            a.reminders_sent = waited
            if a.job_id not in reminded_jobs:
                reminded_jobs.add(a.job_id)
                n = sum(1 for p in pending if p.job_id == a.job_id)
                msg = (f"{n} approval(s) have been waiting {waited} day(s). Amber has not sent anything "
                       "and will keep waiting for your decision.")
                add_event(db, a.job_id, "approval_reminder", msg, a.step_id)
                notify(db, kind="approval", title="Approval still waiting", body=msg, job_id=a.job_id)
                happened.append(msg)
    return happened, sorted(to_continue)


def force_reply(db: Session, ext_id: str) -> tuple[str, str]:
    ext = db.get(ExternalResponse, ext_id)
    if not ext:
        raise LookupError("Waiting item not found")
    if ext.status != "waiting":
        raise ValueError("This item is no longer waiting for a reply")
    return generate_reply(db, ext)["summary"], ext.job_id


# ---------------------------------------------------------------- shared by the REST API and the MCP server
def continue_jobs(db: Session, job_ids: list[str]) -> list[str]:
    """Put jobs that were waiting for a reply back on the queue. Returns the ids that were resumed."""
    from app.models import Job
    from app.workers import worker  # avoid an import cycle

    from app.services.stuck import stuck_jobs

    resumed = []
    stuck = {j.id for j in stuck_jobs(db)}  # waiting for something that no longer exists
    for jid in dict.fromkeys([*job_ids, *sorted(stuck)]):
        job = db.get(Job, jid)
        if job and (job.status == "waiting_response" or jid in stuck):
            job.status = "in_progress"
            job.status_message = "New information arrived. Amber is checking it."
            resumed.append(jid)
    db.commit()
    for jid in resumed:
        worker.submit(jid)
    return resumed


def apply_event(db: Session, e: dict) -> list[str]:
    """Make one world event happen (seeded, or started by hand from the demo controls)."""
    from app.services.approvers import start_leave
    from app.tools import faults

    kind = e["kind"]
    if kind == "approver_leave":
        out = start_leave(db, int(e.get("days", 3)))
    elif kind == "price_change":
        out = price_change(db, float(e.get("percent", 5)), e.get("quotation_id"))
    elif kind == "tool_outage":
        faults.inject(e["tool"], times=int(e.get("times", 1)))
        out = [f"The '{e['tool']}' service is down for the next {e.get('times', 1)} call(s) (simulated outage)."]
    else:
        raise ValueError(f"Unknown event '{kind}'")
    log_activity(db, job_id=None, action=f"Simulation event: {kind.replace('_', ' ')}", category="system",
                 status="info", output_summary=" ".join(out), is_simulated=True)
    return out


def price_change(db: Session, percent: float, quotation_id: str | None = None) -> list[str]:
    """A supplier revises a quoted price AFTER the quote. Amber must notice before ordering."""
    q = db.get(Quotation, quotation_id) if quotation_id else None
    if q is None:  # prefer a quotation someone is about to order from
        ids = [a.proposed_changes.get("quotation_id") for a in db.scalars(select(ApprovalRequest).where(
            ApprovalRequest.action_type == "place_purchase_order", ApprovalRequest.status.in_(("pending", "approved"))))]
        q = next((db.get(Quotation, i) for i in ids if i and db.get(Quotation, i)), None) or db.scalars(
            select(Quotation).order_by(Quotation.id)).first()
    if q is None:
        return ["No quotation to change."]
    old, new = q.amount, float(round(q.amount * (1 + percent / 100)))
    q.amount = new
    q.details = {**(q.details or {}), "price_history": [*(q.details or {}).get("price_history", []),
                                                        {"old": old, "new": new, "day": get_clock(db).day}]}
    vendor = q.vendor
    msg = (f"{vendor.name} revised quotation {q.reference}: {q.currency} {old:,.0f} -> {q.currency} {new:,.0f} "
           f"({percent:+g}%).")
    db.add(EmailMessage(project_id=q.project_id, vendor_id=vendor.id, thread_id=f"thr_price_{q.id}",
                        direction="inbound", from_addr=vendor.contact_email or "vendor@demo", to_addr=PM_ADDRESS,
                        subject=f"Revised price - quotation {q.reference}",
                        body=f"Hello,\n\nDue to material costs, the price for quotation {q.reference} is now "
                             f"{q.currency} {new:,.0f}.\n\nRegards,\n{vendor.name}",
                        sent_at=utcnow(), is_simulated=True, is_demo=True))
    for a in db.scalars(select(ApprovalRequest).where(ApprovalRequest.action_type == "place_purchase_order",
                                                      ApprovalRequest.status == "pending")):
        if a.proposed_changes.get("quotation_id") == q.id:
            add_event(db, a.job_id, "price_changed", f"{msg} The purchase order waiting for approval uses the old "
                      "price - Amber will check the price again before ordering.", a.step_id)
            notify(db, kind="alert", title="A quoted price changed", body=msg, job_id=a.job_id)
    return [msg]


def advance_and_continue(db: Session, days: int) -> dict:
    """Move simulated time forward, log it, and continue every job whose reply arrived."""
    if not 1 <= days <= 14:
        raise ValueError("days must be between 1 and 14")
    happened, job_ids = advance(db, days)
    log_activity(db, job_id=None, action=f"Simulation: advanced time by {days} day(s)", category="system",
                 status="info", output_summary=" | ".join(happened), is_simulated=True)
    resumed = continue_jobs(db, job_ids)
    return {"day": get_clock(db).day, "happened": happened, "resumed_jobs": resumed}
