"""Spreadsheet tools: the submittal tracker.

In this version the tracker rows live in the Submittals table (the .xlsx in the
document register is its source). Phase 4 adds reading real uploaded workbooks.
"""
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import clock
from app.models import Submittal
from app.tools.runner import tool

TRACKER_SOURCE = "Alpha_Submittal_Tracker.xlsx"


def _row(s: Submittal, today: date) -> dict:
    return {
        "id": s.id, "number": s.number, "title": s.title, "spec_section": s.spec_section,
        "status": s.status, "required_by": s.required_by.isoformat(),
        "submitted_on": s.submitted_on.isoformat() if s.submitted_on else None,
        "days_overdue": max(0, (today - s.required_by).days) if s.status in ("not_submitted", "revise_resubmit") else 0,
        "has_document": bool(s.document_id), "document_id": s.document_id,
        "vendor_id": s.vendor_id, "vendor": s.vendor.name if s.vendor else None, "notes": s.notes,
    }


@tool("read_submittal_tracker", "Read every row of the submittal tracker", "spreadsheet")
def read_submittal_tracker(db: Session, project_id: str) -> dict:
    today = clock.today(db)
    rows = [_row(s, today) for s in db.scalars(
        select(Submittal).where(Submittal.project_id == project_id).order_by(Submittal.number))]
    return {"rows": rows, "source": TRACKER_SOURCE,
            "_summary": f"{len(rows)} submittal rows", "_message": f"Read the submittal tracker ({len(rows)} rows)"}


@tool("find_overdue_items", "Identify submittals overdue by more than N days", "spreadsheet")
def find_overdue_items(db: Session, project_id: str, min_days_overdue: int = 0) -> dict:
    rows = read_submittal_tracker(db, project_id)["rows"]
    overdue = [r for r in rows if r["days_overdue"] > min_days_overdue]
    overdue.sort(key=lambda r: -r["days_overdue"])
    return {"items": overdue, "total_rows": len(rows), "threshold_days": min_days_overdue, "source": TRACKER_SOURCE,
            "_summary": f"{len(overdue)} of {len(rows)} submittals overdue by more than {min_days_overdue} days",
            "_message": f"Compared due dates with today: {len(overdue)} submittals more than {min_days_overdue} days overdue"}
