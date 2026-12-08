"""General read tools for the agent loop (Phase 2).

The fixed skills each answer one kind of question. These tools let the model
answer questions nobody wrote a skill for ("which POs have no delivery record?")
by reading the project's tables itself and doing the reasoning.

All of them are READ-ONLY, so the loop may call them freely. Every row carries
its `id`, so the model can cite exactly which records its answer rests on.
"""
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import clock
from app.models import (
    DeliveryRecord, EmailMessage, ProjectDocument, PurchaseOrder, Quotation, ScheduleActivity, Submittal, Vendor,
)
from app.tools.runner import tool

# table name the model uses -> (model, columns it may see)
TABLES = {
    "submittals": (Submittal, ["id", "number", "title", "spec_section", "status", "required_by", "submitted_on",
                               "committed_date", "vendor_id", "document_id", "notes"]),
    "purchase_orders": (PurchaseOrder, ["id", "po_number", "description", "vendor_id", "amount", "currency",
                                        "status", "issued_on"]),
    "deliveries": (DeliveryRecord, ["id", "purchase_order_id", "item", "planned_date", "revised_date",
                                    "actual_date", "status", "notes"]),
    "schedule": (ScheduleActivity, ["id", "activity_code", "name", "start_date", "finish_date", "predecessors",
                                    "depends_on_delivery_id", "is_critical", "total_float_days",
                                    "percent_complete"]),
    "vendors": (Vendor, ["id", "name", "trade", "contact_name", "contact_email", "phone"]),
    "quotations": (Quotation, ["id", "vendor_id", "package", "reference", "amount", "currency", "lead_time_weeks",
                               "valid_until"]),
    "documents": (ProjectDocument, ["id", "title", "filename", "doc_type", "file_format", "uploaded_at"]),
    "emails": (EmailMessage, ["id", "vendor_id", "thread_id", "direction", "from_addr", "to_addr", "subject",
                              "sent_at"]),
}
OPS = ("eq", "ne", "lt", "lte", "gt", "gte", "contains", "is_empty", "not_empty")
MAX_ROWS = 200


def _plain(v):  # noqa: ANN001, ANN202 - JSON-friendly value
    return v.isoformat() if isinstance(v, (date, datetime)) else v


def _matches(value, op: str, target: str) -> bool:  # noqa: ANN001
    if op == "is_empty":
        return value in (None, "", [])
    if op == "not_empty":
        return value not in (None, "", [])
    if value is None:
        return False
    if op == "contains":
        return str(target).lower() in str(value).lower()
    a, b = value, target
    if isinstance(value, bool):
        b = str(target).lower() in ("true", "1", "yes")
    elif isinstance(value, (int, float)):
        try:
            b = float(target)
        except (TypeError, ValueError):
            raise ValueError(f"'{target}' is not a number") from None
    else:  # strings and ISO dates compare correctly as text
        a, b = str(value), str(target)
    return {"eq": a == b, "ne": a != b, "lt": a < b, "lte": a <= b, "gt": a > b, "gte": a >= b}[op]


@tool("query_records", "Read rows from one project table, optionally filtered. Tables: "
      + ", ".join(TABLES) + ". Each filter is {field, op, value}; op is one of " + ", ".join(OPS)
      + ". Dates are YYYY-MM-DD. Returns at most 200 rows.", "project")
def query_records(db: Session, project_id: str, table: str, filters: list[dict] | None = None,
                  fields: list[str] | None = None) -> dict:
    if table not in TABLES:
        raise ValueError(f"Unknown table '{table}'. Use one of: {', '.join(TABLES)}")
    model, columns = TABLES[table]
    for f in filters or []:
        if not isinstance(f, dict) or f.get("field") not in columns:
            raise ValueError(f"Bad filter {f!r}: field must be one of {', '.join(columns)}")
        if f.get("op", "eq") not in OPS:
            raise ValueError(f"Bad filter op '{f.get('op')}': use one of {', '.join(OPS)}")
    shown = [c for c in (fields or columns) if c in columns]
    if "id" not in shown:
        shown.insert(0, "id")  # always keep the id, so the answer can cite the record

    rows = []
    for r in db.scalars(select(model).where(model.project_id == project_id)):
        if all(_matches(getattr(r, f["field"]), f.get("op", "eq"), f.get("value")) for f in filters or []):
            rows.append({c: _plain(getattr(r, c)) for c in shown})
    truncated = len(rows) > MAX_ROWS
    return {"table": table, "rows": rows[:MAX_ROWS], "row_count": len(rows), "truncated": truncated,
            "_summary": f"{len(rows)} row(s) from {table}",
            "_message": f"Read {len(rows)} row(s) from the {table.replace('_', ' ')} table"}


@tool("get_today", "Today's date (the project's 'now'), as YYYY-MM-DD", "project")
def get_today(db: Session, project_id: str) -> dict:
    today = clock.today(db).isoformat()
    return {"today": today, "_summary": today, "_message": f"Checked today's date ({today})"}


@tool("days_between", "Number of calendar days from `start` to `end` (both YYYY-MM-DD); negative if end is earlier",
      "project")
def days_between(db: Session, project_id: str, start: str, end: str) -> dict:
    try:
        days = (date.fromisoformat(end) - date.fromisoformat(start)).days
    except ValueError as e:
        raise ValueError(f"Dates must look like 2027-03-15 ({e})") from None
    return {"start": start, "end": end, "days": days, "_summary": f"{days} day(s)",
            "_message": f"Counted {days} day(s) from {start} to {end}"}
