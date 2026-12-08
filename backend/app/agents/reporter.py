"""REPORT: Amber's final report, built only from recorded step results."""
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.common import utcnow
from app.agents.types import SpecialistResult
from app.models import ApprovalRequest, Job


def _evidence_line(e: dict) -> str:
    """- [document] Main busbar — Spec_26-23-00.pdf, p.1: "Main busbar 4000 A minimum" """
    where = e.get("source") or ""
    if e.get("page"):
        where += f", p.{e['page']}"
    line = f"- [{e['type']}] {e['label']}" + (f" — {where.lstrip(', ')}" if where else "")
    if e.get("quote"):
        line += f": “{e['quote'][:200]}”"
    return line


def build_final_report(db: Session, job: Job) -> SpecialistResult:
    steps = [s for s in job.steps if s.skill != "final_report"]
    done = [s for s in steps if s.status == "completed"]
    approvals = list(db.scalars(select(ApprovalRequest).where(ApprovalRequest.job_id == job.id)))

    recs, missing, assumptions, conflicts, evidence = [], [], [], [], []
    lines = [
        f"# {job.title}",
        f"_Project: {job.project.name} · "
        f"Report prepared {utcnow():%d %b %Y %H:%M} UTC_",
        "",
        "## Your instruction",
        f"> {job.instruction}",
        "",
        "## Results",
    ]
    for i, s in enumerate(steps, 1):
        rd = s.result_data or {}
        icon = "✅" if s.status == "completed" else "⏳" if s.status.startswith("waiting") else "⚠️"
        lines.append(f"**{i}. {s.title}** {icon}  ")
        lines.append(s.result_summary or "Not completed.")
        for f in rd.get("findings", [])[:8]:
            lines.append(f"- {f['label']}: {f['detail']}")
        ver = rd.get("verification")
        if ver:
            lines.append(f"  _Verification: {ver['summary']}_")
        lines.append("")
        recs += rd.get("recommendations", [])
        missing += rd.get("missing_information", [])
        assumptions += rd.get("assumptions", [])
        conflicts += rd.get("conflicts", [])
        evidence += rd.get("evidence", [])

    if conflicts:
        lines += ["## Conflicting evidence", *[f"- {c}" for c in conflicts], ""]
    if recs:
        lines += ["## Recommendations", *[f"- {r}" for r in dict.fromkeys(recs)], ""]
    if approvals:
        lines += ["## Actions and approvals"]
        for a in approvals:
            lines.append(f"- {a.title}: **{a.status}**" + (" (simulated mailbox)" if a.status == "executed" else ""))
        lines.append("")
    if missing:
        lines += ["## Missing information (not assumed)", *[f"- {m}" for m in dict.fromkeys(missing)], ""]
    if assumptions:
        lines += ["## Assumptions", *[f"- {a}" for a in dict.fromkeys(assumptions)], ""]
    uniq = {(e["type"], e["id"], e.get("page"), e.get("quote")): e for e in evidence}
    lines += ["## Evidence", *[_evidence_line(e) for e in uniq.values()]]

    report = "\n".join(lines)
    return SpecialistResult(
        summary=f"Final report prepared: {len(done)} of {len(steps)} steps completed, "
                f"{len(uniq)} evidence references.",
        evidence=list(uniq.values()), 
        data={"report_markdown": report},
    )
