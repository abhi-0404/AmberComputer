"""One place that creates notifications - and respects the user's notification settings."""
from sqlalchemy.orm import Session

from app.models import Notification
from app.services.settings import notifications_enabled


def notify(db: Session, *, kind: str, title: str, body: str = "", job_id: str | None = None,
           user_id: str | None = "usr_demo") -> None:
    if notifications_enabled(db, kind):
        db.add(Notification(user_id=user_id, job_id=job_id, kind=kind, title=title, body=body))
