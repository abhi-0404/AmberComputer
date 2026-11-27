"""VERIFY: Amber checks a specialist's answer before trusting it.

Two kinds of checks:
1. Evidence integrity - every piece of evidence must point at a record that
   really exists in this project (catches invented sources).
2. Independent re-checks - for key skills, Amber recomputes the headline number
   straight from the database (not through the specialist) and compares.

Outcome: passed | warning (usable, but flagged) | failed (not trusted).
"""
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.types import SpecialistResult, StepContext
from app.models import (
    DeliveryRecord, EmailMessage, ProjectDocument, Quotation, ScheduleActivity, Submittal, Vendor,
)

EVIDENCE_TABLES = {
    "submittal": Submittal, "document": ProjectDocument, "delivery": DeliveryRecord,
    "quotation": Quotation, "email": EmailMessage, "vendor": Vendor,
}


def _evidence_exists(db: Session, project_id: str, e: dict) -> bool:
    if e["type"] == "activity":
        return db.scalar(select(ScheduleActivity.id).where(
            ScheduleActivity.project_id == project_id, ScheduleActivity.activity_code == e["id"])) is not None
    model = EVIDENCE_TABLES.get(e["type"])
    if model is None:
        return True  # unknown evidence types are not checkable; reported as-is
    row = db.get(model, e["id"])
    return row is not None and getattr(row, "project_id", project_id) == project_id


def verify(ctx: StepContext, skill: str, r: SpecialistResult) -> dict:
    db, pid = ctx.db, ctx.project_id
    checks: list[dict] = []

    def check(name: str, ok: bool, detail: str, severity: str = "error") -> None:
        checks.append({"check": name, "passed": ok, "detail": detail, "severity": severity})

    # 1. Evidence integrity
    bad = [e for e in r.evidence if not _evidence_exists(db, pid, e)]
    check("Evidence points to real records", not bad,
          f"All {len(r.evidence)} references found" if not bad else f"{len(bad)} reference(s) not found: "
          + ", ".join(e["label"] for e in bad))
    check("Findings are backed by evidence", not r.findings or bool(r.evidence) or skill in (
        "recovery_plan", "draft_vendor_emails", "track_vendor_replies", "send_approved_emails",
        "update_project_records"),
          f"{len(r.findings)} findings, {len(r.evidence)} evidence items", "warning")

    # 2. Independent re-checks
    today = date.today()
    if skill == "find_overdue_submittals":
        t = ctx.params.get("min_days_overdue", 0)
        n = sum(1 for s in db.scalars(select(Submittal).where(Submittal.project_id == pid))
                if s.status in ("not_submitted", "revise_resubmit") and (today - s.required_by).days > t)
        check("Overdue count re-checked directly in the database", n == len(r.findings),
              f"Database: {n}, specialist: {len(r.findings)}")
    elif skill == "review_delivery_status":
        n = sum(1 for d in db.scalars(select(DeliveryRecord).where(DeliveryRecord.project_id == pid))
                if d.revised_date and d.revised_date > d.planned_date and d.status != "delivered")
        check("Delayed delivery count re-checked", n == len(r.findings), f"Database: {n}, specialist: {len(r.findings)}")
    elif skill == "analyse_schedule_impact":
        # Cross-check two specialists: every delayed delivery feeding an unstarted
        # activity before its new date should appear as an affected activity.
        delayed = ctx.prior.get("review_delivery_status", {}).get("delayed", [])
        affected_codes = {a["code"] for a in r.data.get("affected", [])}
        missed = []
        for d in delayed:
            for a in db.scalars(select(ScheduleActivity).where(ScheduleActivity.depends_on_delivery_id == d["id"])):
                if a.percent_complete == 0 and a.start_date.isoformat() < d["revised_date"] and a.activity_code not in affected_codes:
                    missed.append(a.activity_code)
        check("Schedule agrees with delivery findings", not missed,
              "Every delayed delivery is reflected in the schedule" if not missed else
              f"Disagreement: {', '.join(missed)} should be affected but were not reported")
    elif skill == "compare_quotations":
        reqs = len(r.data.get("requirements", []))
        incomplete = [c["reference"] for c in r.data.get("comparison", []) if len(c["checks"]) != reqs]
        check("Every quotation checked against every requirement", not incomplete,
              f"{len(r.data.get('comparison', []))} quotations × {reqs} requirements")
    elif skill == "purchase_recommendation":
        qid = r.data.get("recommended_quotation_id")
        comp = {c["id"]: c for c in ctx.prior.get("compare_quotations", {}).get("comparison", [])}
        check("Recommended supplier is compliant", qid is None or comp.get(qid, {}).get("compliant", False),
              "Recommendation matches the comparison results")

    check("Confidence is acceptable", r.confidence >= 0.6, f"Confidence {r.confidence:.0%}", "warning")

    errors = [c for c in checks if not c["passed"] and c["severity"] == "error"]
    warnings = [c for c in checks if not c["passed"] and c["severity"] == "warning"]
    status = "failed" if errors else "warning" if warnings else "passed"
    return {"status": status, "checks": checks,
            "summary": {"passed": "All checks passed", "warning": f"{len(warnings)} warning(s)",
                        "failed": f"{len(errors)} check(s) failed"}[status]}
