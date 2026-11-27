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

from app.models import (
    ApprovalRequest, DeliveryRecord, EmailMessage, ExternalResponse, Job, Submittal, Vendor,
)
from app.models.common import utcnow
from app.services.journal import add_event, log_activity
from app.services.notify import notify
from app.services.settings import get_section
from app.simulation.clock import get_clock
from app.simulation.scenarios import REPLY_TIMEOUT_DAYS, scenario_for
from app.tools.email import PM_ADDRESS


def schedule_wait(db: Session, ext: ExternalResponse) -> None:
    """Called when Amber starts waiting for a vendor: decide (deterministically) when they reply."""
    day = get_clock(db).day
    sc = scenario_for(ext.vendor_id)
    ext.created_sim_day = day
    ext.reply_due_day = day + sc.reply_after_days if sc.reply_after_days is not None else None
    ext.timeout_day = day + int(get_section(db, "execution")["reply_timeout_days"] or REPLY_TIMEOUT_DAYS)


def generate_reply(db: Session, ext: ExternalResponse) -> dict:
    """Create the vendor's (simulated) reply email and record what it says."""
    vendor = db.get(Vendor, ext.vendor_id) if ext.vendor_id else None
    approval = db.get(ApprovalRequest, ext.approval_id) if ext.approval_id else None
    items = (approval.proposed_changes or {}).get("items", []) if approval else []
    sc = scenario_for(ext.vendor_id)
    today = date.today()

    commitments, delivery_changes, lines = [], [], []
    for it in items:
        if it["kind"] == "submittal":
            s = db.get(Submittal, it["id"])
            if s:
                promised = (today + timedelta(days=max(1, sc.commit_in_days))).isoformat()
                commitments.append({"submittal_id": s.id, "number": s.number, "date": promised})
                lines.append(f"- {s.number}: we will submit by {promised}.")
        elif it["kind"] == "delivery":
            d = db.get(DeliveryRecord, it["id"])
            if d:
                old = d.revised_date or d.planned_date
                if sc.delivery_shift_days:
                    new = old + timedelta(days=sc.delivery_shift_days)
                    delivery_changes.append({"delivery_id": d.id, "item": d.item, "old": old.isoformat(),
                                             "new": new.isoformat(), "shift_days": sc.delivery_shift_days})
                    lines.append(f"- {d.item}: delivery now expected {new.isoformat()} "
                                 f"({'earlier' if sc.delivery_shift_days < 0 else 'later'} than {old.isoformat()}).")
                else:
                    lines.append(f"- {d.item}: delivery date of {old.isoformat()} is confirmed.")

    name = vendor.name if vendor else "The vendor"
    body = "Hello,\n\n" + (sc.note + "\n\n" if sc.note else "") + "\n".join(lines) + f"\n\nRegards,\n{name}"
    msg = EmailMessage(project_id=approval.project_id if approval else db.get(Job, ext.job_id).project_id,
                       vendor_id=ext.vendor_id, thread_id=(approval.proposed_changes.get("thread_id") if approval else None)
                       or f"thr_reply_{ext.id}", direction="inbound",
                       from_addr=vendor.contact_email if vendor else "vendor@demo", to_addr=PM_ADDRESS,
                       subject=f"RE: {(approval.proposed_changes or {}).get('subject', 'Follow-up') if approval else 'Follow-up'}",
                       body=body, sent_at=utcnow(), is_simulated=True, is_demo=True)
    db.add(msg)
    db.flush()

    parts = []
    if commitments:
        parts.append(f"promised {len(commitments)} submittal date(s)")
    if delivery_changes:
        parts.append(", ".join(f"moved {c['item']} {abs(c['shift_days'])} days "
                               f"{'earlier' if c['shift_days'] < 0 else 'later'}" for c in delivery_changes))
    summary = f"{name} replied: " + ("; ".join(parts) if parts else "confirmed the current dates") + "."
    ext.status, ext.received_at = "received", utcnow()
    ext.payload = {"summary": summary, "message_id": msg.id, "vendor": name, "vendor_id": ext.vendor_id,
                   "commitments": commitments, "delivery_changes": delivery_changes,
                   "received_sim_day": get_clock(db).day}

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


def advance(db: Session, days: int) -> tuple[list[str], list[str]]:
    """Move the simulated clock forward. Returns (messages, job_ids_to_continue)."""
    clock = get_clock(db)
    clock.day += days
    day = clock.day
    happened: list[str] = [f"Simulated time moved forward {days} day(s) - it is now day {day}."]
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
