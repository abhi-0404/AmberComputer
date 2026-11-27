"""Registry of specialist agents. Amber (the coordinator) looks them up by key."""
from app.agents.specialists.base import Specialist
from app.agents.specialists.communication import CommunicationAgent
from app.agents.specialists.document import DocumentIntelligenceAgent
from app.agents.specialists.procurement import ProcurementAgent
from app.agents.specialists.risk import RiskIntelligenceAgent
from app.agents.specialists.schedule import ScheduleIntelligenceAgent

SPECIALISTS: dict[str, Specialist] = {s.key: s for s in [
    DocumentIntelligenceAgent(), ProcurementAgent(), ScheduleIntelligenceAgent(),
    CommunicationAgent(), RiskIntelligenceAgent(),
]}

__all__ = ["SPECIALISTS", "Specialist"]
