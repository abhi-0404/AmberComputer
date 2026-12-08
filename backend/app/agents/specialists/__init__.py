"""Registry of specialist agents. Amber (the coordinator) looks them up by key.

In-process specialists answer skills directly. REMOTE specialists live in a separate service
(app/remote) and are reached only through their contract - here they are listed so people can see them,
and so their calls show up in the job's Specialist Activity like everyone else's.
"""
from app.agents.specialists.analyst import AnalystAgent
from app.agents.specialists.base import Specialist
from app.agents.specialists.communication import CommunicationAgent
from app.agents.specialists.document import DocumentIntelligenceAgent
from app.agents.specialists.procurement import ProcurementAgent
from app.agents.specialists.risk import RiskIntelligenceAgent
from app.agents.specialists.schedule import ScheduleIntelligenceAgent
from app.remote.contracts import REMOTE_CONTRACTS


class RemoteSpecialist(Specialist):
    """A specialist that runs in the separate specialist service. It has no skills here: the conductor
    calls it through app.remote.client with its contract."""

    remote = True

    def __init__(self, key: str):
        c = REMOTE_CONTRACTS[key]
        self.key, self.name, self.purpose, self.contract = key, c.title, c.purpose, c.label
        self.capabilities = ["Estimate a delivery date range", f"Contract {c.label}", "Runs as a separate service"]


SPECIALISTS: dict[str, Specialist] = {s.key: s for s in [
    DocumentIntelligenceAgent(), ProcurementAgent(), ScheduleIntelligenceAgent(),
    CommunicationAgent(), RiskIntelligenceAgent(), AnalystAgent(),
    *(RemoteSpecialist(k) for k in REMOTE_CONTRACTS),
]}

__all__ = ["SPECIALISTS", "RemoteSpecialist", "Specialist"]
