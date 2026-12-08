from app.agents.specialists.base import Specialist, ev
from app.agents.types import SpecialistResult, StepContext

LEVEL = {1: "Low", 2: "Medium", 3: "High"}


class RiskIntelligenceAgent(Specialist):
    key = "risk"
    name = "Risk Intelligence Agent"
    purpose = "Identifies project risks, evaluates their potential impact and prepares risk summaries."
    capabilities = ["Identify risks", "Score likelihood × impact", "Prepare risk registers", "Suggest mitigations"]

    def skill_assess_risks(self, ctx: StepContext) -> SpecialistResult:
        p = ctx.prior
        risks = []
        for s in p.get("find_overdue_submittals", {}).get("overdue", []):
            likelihood = 3 if s["days_overdue"] > 14 else 2
            risks.append({"title": f"{s['number']} {s['title']} overdue {s['days_overdue']} days",
                          "owner": s["vendor"], "likelihood": likelihood, "impact": 2,
                          "mitigation": f"Escalate with {s['vendor']} and agree a firm submission date.",
                          "evidence": ev("submittal", s["id"], s["number"], "Submittal tracker")})
        impact = p.get("analyse_schedule_impact", {})
        for d in p.get("review_delivery_status", {}).get("delayed", []):
            end = impact.get("project_end_delay_days", 0)
            p80 = (d.get("forecast") or {}).get("p80")
            risks.append({"title": f"{d['item']} delayed {d['slip_days']} days"
                                   + (f" (could reach {p80} at P80)" if p80 and p80 > d["revised_date"] else ""),
                          "owner": d["vendor"],
                          "likelihood": 3, "impact": 3 if end > 0 else 2,
                          "mitigation": "Request expedited or partial shipment; confirm a firm date in writing.",
                          "evidence": ev("delivery", d["id"], d["po_number"], "Delivery records")})
        if impact.get("project_end_delay_days", 0) > 0:
            risks.append({"title": f"Project end date at risk (+{impact['project_end_delay_days']} days)",
                          "owner": "Project team", "likelihood": 3, "impact": 3,
                          "mitigation": "Review recovery options with the site team this week.",
                          "evidence": ev("activity", impact["end_activity"]["code"], impact["end_activity"]["name"],
                                         "Schedule impact analysis")})
        for m in p.get("check_missing_documents", {}).get("missing_documents", []):
            risks.append({"title": f"{m['number']} file missing from register", "owner": m["vendor"],
                          "likelihood": 2, "impact": 1, "mitigation": "File the emailed copy or request it again.",
                          "evidence": ev("submittal", m["id"], m["number"], "Submittal tracker")})
        for r in risks:
            r["score"] = r["likelihood"] * r["impact"]
            r["level"] = "High" if r["score"] >= 6 else "Medium" if r["score"] >= 3 else "Low"
        risks.sort(key=lambda r: -r["score"])
        high = sum(r["level"] == "High" for r in risks)
        return SpecialistResult(
            summary=f"{len(risks)} risks identified, {high} rated high." if risks else
                    "No risks were found in the information gathered so far.",
            findings=[{"label": r["title"], "detail": f"{r['level']} (likelihood {LEVEL[r['likelihood']]}, "
                                                      f"impact {LEVEL[r['impact']]}) · owner: {r['owner']} · {r['mitigation']}"}
                      for r in risks],
            evidence=[r["evidence"] for r in risks],
            assumptions=["Scores use a simple 3×3 likelihood × impact matrix."],
            recommendations=[r["mitigation"] for r in risks if r["level"] == "High"][:4],
            data={"risks": risks},
        )
