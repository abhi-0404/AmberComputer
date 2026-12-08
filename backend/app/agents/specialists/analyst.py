"""Analyst Agent - takes the jobs no fixed skill was built for (Phase 2).

The other specialists each run a pre-written method. The Analyst instead runs
the agent loop (app/agents/loop.py): an AI model decides which read tools to call,
looks at the results and works the answer out. That is what lets Amber answer a
new kind of question ("which POs have no delivery record?") without new code.

It needs a real AI model. Without one it says so - it never guesses.
"""
from app.agents.loop import run_agent_loop
from app.agents.specialists.base import Specialist
from app.agents.types import SpecialistResult, StepContext
from app.ai import get_provider


class AnalystAgent(Specialist):
    key = "analyst"
    name = "Analyst Agent"
    purpose = "Works out questions no fixed skill covers, step by step, using read-only tools (needs an AI model)."
    capabilities = ["Query any project table", "Cross-check records", "Count days between dates",
                    "Ask for approval before any outside action"]

    def skill_investigate(self, ctx: StepContext) -> SpecialistResult:
        provider, note = get_provider(ctx.db)
        if provider.is_deterministic:
            return SpecialistResult(
                summary="This question needs an AI model, and none is available - so Amber did not guess.",
                missing_information=["An AI model: add an API key in backend/.env and choose it in Settings"
                                     + (f" ({note})" if note else "")],
                data={"needs_human": True, "answer": ""})
        return run_agent_loop(ctx, provider)
