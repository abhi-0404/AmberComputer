from app.agents.specialists.base import Specialist, ev
from app.agents.types import SpecialistResult, StepContext


class ScheduleIntelligenceAgent(Specialist):
    key = "schedule"
    name = "Schedule Intelligence Agent"
    purpose = "Reviews project schedules, identifies delays, checks task dependencies and analyses schedule impact."
    capabilities = ["Read project schedules", "Compare planned vs revised dates", "Trace dependencies",
                    "Calculate end-date impact", "Propose recovery options"]

    def skill_analyse_schedule_impact(self, ctx: StepContext) -> SpecialistResult:
        ctx.tools.run("read_schedule")
        impact = ctx.tools.run("calculate_delay_impact")
        affected = impact["affected"]
        end = impact["project_end_delay_days"]
        # Phase 6: the same forward pass with every open delivery at its P80 date - the plausible bad case
        ranges = ctx.tools.run("forecast_deliveries")["forecasts"]
        p80 = ctx.tools.run("calculate_delay_impact", delivery_dates={k: f["p80"] for k, f in ranges.items()})
        impact = {**impact, "p80_project_end_delay_days": max(end, p80["project_end_delay_days"]),
                  "p80_forecast_end": p80["forecast_end"], "delivery_forecasts": ranges}
        summary = (f"{len(affected)} activities move. Forecast finish of '{impact['end_activity']['name']}' moves "
                   f"{end} days ({impact['baseline_end']} → {impact['forecast_end']})." if end > 0 else
                   f"{len(affected)} activities move, but available float absorbs it - the end date is unchanged."
                   if affected else "No activities are affected by the current delivery dates.")
        if impact["p80_project_end_delay_days"] > end:
            summary += (f" If deliveries slip as their vendors' history suggests (P80), the end could move up to "
                        f"{impact['p80_project_end_delay_days']} days ({impact['p80_forecast_end']}).")
        return SpecialistResult(
            summary=summary,
            findings=[{"label": f"{a['code']} {a['name']}",
                       "detail": f"Starts {a['shift_days']} days later ({a['baseline_start']} → {a['new_start']}) "
                                 f"because of {a['driven_by']}"} for a in affected],
            evidence=[ev("activity", a["code"], f"{a['code']} {a['name']}", "Alpha_Master_Schedule_Rev4.xlsx")
                      for a in affected],
            assumptions=["Activity durations stay as planned.",
                         "The P80 case uses each vendor's past deliveries (synthetic in the demo).",
                         "Work cannot start before its equipment arrives or its predecessors finish."],
            data=impact,
        )

    def skill_recovery_plan(self, ctx: StepContext) -> SpecialistResult:
        impact = ctx.prior.get("analyse_schedule_impact", {})
        delayed = ctx.prior.get("review_delivery_status", {}).get("delayed", [])
        end = impact.get("project_end_delay_days", 0)
        affected = impact.get("affected", [])
        direct = [a for a in affected if a["direct"]]
        options = []
        for a in direct:
            d = next((x for x in delayed if x["item"] in (a["driven_by"] or "")), None)
            who = f"{d['vendor']} " if d else ""
            options.append(f"Ask {who}to expedite or part-ship '{a['driven_by'].replace('late delivery: ', '')}': "
                           f"each day gained removes a day of the {a['shift_days']}-day slip on {a['code']}.")
        if end > 0:
            options.append(f"Add a second shift to '{impact['end_activity']['name']}' or its predecessor "
                           f"(Energisation & testing) to recover the {end}-day end-date slip.")
            options.append("Re-sequence work so units that arrive first are installed first, keeping crews busy.")
        else:
            options.append("No end-date impact today. Watch the remaining float on the affected activities weekly.")
        return SpecialistResult(
            summary=(f"{len(options)} recovery options to recover the {end}-day slip. These are options for the "
                     "project team to decide on - Amber has not changed the schedule." if end > 0 else
                     "No recovery needed for the end date; monitoring actions are suggested."),
            findings=[{"label": f"Option {i}", "detail": o} for i, o in enumerate(options, 1)],
            evidence=[ev("activity", a["code"], f"{a['code']} {a['name']}", "Schedule impact analysis") for a in direct],
            assumptions=["Vendors may be able to expedite; this has not been confirmed with them."],
            recommendations=options, data={"options": options},
        )
