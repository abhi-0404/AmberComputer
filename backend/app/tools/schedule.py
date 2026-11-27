"""Schedule tools: read the programme and calculate the effect of late deliveries.

`calculate_delay_impact` runs a simple *forward pass* (the core of the Critical
Path Method): an activity can start only after all its predecessors finish AND
after the equipment it needs has arrived. Comparing the new dates with the
baseline shows exactly which activities - and the project end - move.
"""
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import DeliveryRecord, ScheduleActivity
from app.tools.runner import tool


def _activities(db: Session, project_id: str) -> list[ScheduleActivity]:
    return list(db.scalars(select(ScheduleActivity).where(ScheduleActivity.project_id == project_id)
                           .order_by(ScheduleActivity.start_date)))


@tool("read_schedule", "Read the construction schedule", "schedule")
def read_schedule(db: Session, project_id: str) -> dict:
    acts = [{"code": a.activity_code, "name": a.name, "start": a.start_date.isoformat(),
             "finish": a.finish_date.isoformat(), "predecessors": a.predecessors, "is_critical": a.is_critical,
             "float_days": a.total_float_days, "percent_complete": a.percent_complete,
             "depends_on_delivery_id": a.depends_on_delivery_id} for a in _activities(db, project_id)]
    return {"activities": acts, "source": "Alpha_Master_Schedule_Rev4.xlsx",
            "_summary": f"{len(acts)} activities", "_message": f"Read the master schedule ({len(acts)} activities)"}


@tool("calculate_delay_impact", "Forward-pass the schedule using revised delivery dates", "schedule")
def calculate_delay_impact(db: Session, project_id: str) -> dict:
    acts = _activities(db, project_id)
    deliveries = {d.id: d for d in db.scalars(select(DeliveryRecord).where(DeliveryRecord.project_id == project_id))}
    by_code = {a.activity_code: a for a in acts}

    new_start: dict[str, date] = {}
    new_finish: dict[str, date] = {}
    cause: dict[str, str] = {}

    def visit(code: str) -> None:  # depth-first so predecessors are computed first
        if code in new_start:
            return
        a = by_code[code]
        for p in a.predecessors:
            visit(p)
        start = a.start_date
        reason = None
        if a.percent_complete == 0:  # started work keeps its dates
            for p in a.predecessors:
                if new_finish[p] + timedelta(days=1) > start:
                    start, reason = new_finish[p] + timedelta(days=1), cause.get(p) or f"predecessor {p}"
            d = deliveries.get(a.depends_on_delivery_id or "")
            if d and d.status != "delivered" and d.revised_date and d.revised_date > start:
                start, reason = d.revised_date, f"late delivery: {d.item}"
        duration = (a.finish_date - a.start_date).days
        new_start[code], new_finish[code] = start, start + timedelta(days=duration)
        if reason:
            cause[code] = reason

    for a in acts:
        visit(a.activity_code)

    affected = []
    for a in acts:
        shift = (new_start[a.activity_code] - a.start_date).days
        if shift > 0:
            affected.append({
                "code": a.activity_code, "name": a.name, "baseline_start": a.start_date.isoformat(),
                "new_start": new_start[a.activity_code].isoformat(), "shift_days": shift,
                "float_days": a.total_float_days, "is_critical": a.is_critical,
                "driven_by": cause.get(a.activity_code), "direct": bool(a.depends_on_delivery_id),
            })
    last = max(acts, key=lambda a: a.finish_date)
    end_delay = (new_finish[last.activity_code] - last.finish_date).days
    return {
        "affected": affected, "end_activity": {"code": last.activity_code, "name": last.name},
        "baseline_end": last.finish_date.isoformat(), "forecast_end": new_finish[last.activity_code].isoformat(),
        "project_end_delay_days": end_delay,
        "_summary": f"{len(affected)} activities move; end date slips {end_delay} days",
        "_message": f"Recalculated the schedule with revised delivery dates: {len(affected)} activities affected",
    }
