"""Project record updates - only PERMITTED fields can be changed.

This is a real write to project data, so it is treated like an external action:
the engine only calls it after approval, with an idempotency key per change.
"""
from datetime import date

from sqlalchemy.orm import Session

from app.models import DeliveryRecord, Submittal
from app.tools.runner import tool

# record type -> (model, fields Amber is allowed to change)
PERMITTED = {
    "submittal": (Submittal, {"committed_date", "notes"}),
    "delivery": (DeliveryRecord, {"revised_date", "notes"}),
}
DATE_FIELDS = {"committed_date", "revised_date"}


@tool("update_project_record", "Update a permitted field on a project record", "project",
      is_external=True, is_simulated=False)
def update_project_record(db: Session, project_id: str, record_type: str, record_id: str, field: str,
                          value: str) -> dict:
    if record_type not in PERMITTED:
        raise ValueError(f"Records of type '{record_type}' cannot be updated by Amber")
    model, allowed = PERMITTED[record_type]
    if field not in allowed:
        raise ValueError(f"Field '{field}' on {record_type} is not permitted for automatic updates")
    row = db.get(model, record_id)
    if not row or row.project_id != project_id:
        raise ValueError(f"{record_type} {record_id} not found in this project")
    old = getattr(row, field)
    new = date.fromisoformat(value) if field in DATE_FIELDS else value
    setattr(row, field, new)
    db.flush()
    old_s = old.isoformat() if hasattr(old, "isoformat") else old
    return {"record_type": record_type, "record_id": record_id, "field": field, "old": old_s, "new": value,
            "_summary": f"{record_type} {record_id}: {field} {old_s} → {value}",
            "_message": f"Updated {record_type} record: {field} changed from {old_s or 'empty'} to {value}"}
