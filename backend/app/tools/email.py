"""Email tools - a MOCK mailbox (no real email server is connected).

`send_email` is an EXTERNAL action: it requires an idempotency key and is only
ever called by the engine after a human approved it. Sent messages are stored
with is_simulated=True and every log entry is labelled "Simulated".
"""
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import EmailMessage
from app.models.common import utcnow
from app.tools.runner import tool

PM_ADDRESS = "pm@demo.ambercomputer.local"


@tool("search_emails", "Search vendor correspondence in the mailbox", "email", is_simulated=True)
def search_emails(db: Session, project_id: str, vendor_id: str | None = None, query: str | None = None) -> dict:
    stmt = select(EmailMessage).where(EmailMessage.project_id == project_id)
    if vendor_id:
        stmt = stmt.where(EmailMessage.vendor_id == vendor_id)
    if query:
        stmt = stmt.where(or_(EmailMessage.subject.ilike(f"%{query}%"), EmailMessage.body.ilike(f"%{query}%")))
    msgs = [{"id": m.id, "thread_id": m.thread_id, "direction": m.direction, "from": m.from_addr, "to": m.to_addr,
             "subject": m.subject, "body": m.body, "sent_at": m.sent_at.isoformat()}
            for m in db.scalars(stmt.order_by(EmailMessage.sent_at.desc()))]
    return {"messages": msgs, "_summary": f"{len(msgs)} message(s)",
            "_message": f"Searched the mailbox (mock) - {len(msgs)} message(s) found"}


@tool("draft_email", "Prepare an email draft (nothing is sent)", "email")
def draft_email(db: Session, project_id: str, to: str, subject: str, body: str) -> dict:
    return {"draft": {"to": to, "from": PM_ADDRESS, "subject": subject, "body": body},
            "_summary": f"Draft to {to}: {subject}", "_message": f"Prepared an email draft for {to} (not sent)"}


@tool("send_email", "Send an approved email (simulated mailbox)", "email", is_external=True, is_simulated=True)
def send_email(db: Session, project_id: str, to: str, subject: str, body: str,
               vendor_id: str | None = None, thread_id: str | None = None) -> dict:
    msg = EmailMessage(project_id=project_id, vendor_id=vendor_id, thread_id=thread_id or f"thr_{utcnow():%Y%m%d%H%M%S}",
                       direction="outbound", from_addr=PM_ADDRESS, to_addr=to, subject=subject, body=body,
                       sent_at=utcnow(), is_simulated=True, is_demo=True)
    db.add(msg)
    db.flush()
    return {"message_id": msg.id, "thread_id": msg.thread_id, "to": to, "simulated": True,
            "_summary": f"Simulated send to {to}", "_message": f"Sent email to {to} (simulated - mock mailbox)"}
