from app.agents.types import SpecialistResult, StepContext


class Specialist:
    """A specialist agent. Each skill it supports is a method named `skill_<key>`."""

    key: str = ""
    name: str = ""
    purpose: str = ""
    capabilities: list[str] = []
    remote: bool = False  # True = runs in the separate specialist service (app/remote)
    contract: str | None = None

    def supports(self, skill: str) -> bool:
        return hasattr(self, f"skill_{skill}")

    def handle(self, skill: str, ctx: StepContext) -> SpecialistResult:
        if not self.supports(skill):
            raise ValueError(f"{self.name} cannot perform '{skill}'")
        return getattr(self, f"skill_{skill}")(ctx)


def ev(type_: str, id_: str, label: str, source: str = "") -> dict:
    """Build one evidence reference."""
    return {"type": type_, "id": id_, "label": label, "source": source}


def money(amount: float, currency: str = "USD") -> str:
    return f"{currency} {amount:,.0f}"
