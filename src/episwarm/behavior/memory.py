"""Agent Episodic Memory and Individual Life Context (Stage T-C).

Maintains individual time-stamped memory traces (exposures, symptoms, sick household members,
measures experienced, rumors heard, decisions taken) and builds non-hallucinatory persona
and memory context summaries for individual decision-making.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
import numpy as np


ROLE_NAMES = {0: "child_dependent", 1: "primary_earner", 2: "caregiver_adult", 3: "elder_resident"}
INCOME_NAMES = {0: "low", 1: "middle", 2: "high"}
ROUTINE_NAMES = {
    0: "student",
    1: "office_worker",
    2: "shift_worker",
    3: "informal_worker",
    4: "homemaker",
    5: "retired",
}


@dataclass
class MemoryEvent:
    """A single time-stamped episodic event experienced by an agent."""
    day: int
    event_type: str  # exposure | symptom_onset | sick_household | measure_experienced | rumor_heard | decision_taken | reflection
    details: Dict[str, Any] = field(default_factory=dict)

    def to_summary(self) -> str:
        """Compact string representation for decision prompts."""
        if self.event_type == "symptom_onset":
            return f"D{self.day}: Developed acute symptoms."
        elif self.event_type == "sick_household":
            return f"D{self.day}: Household member became symptomatic."
        elif self.event_type == "measure_experienced":
            m_type = self.details.get("measure", "intervention")
            return f"D{self.day}: Government enacted {m_type}."
        elif self.event_type == "rumor_heard":
            top = self.details.get("topic", "outbreak")
            bel = self.details.get("belief", 0.5)
            return f"D{self.day}: Heard claim '{top}' (belief: {bel:.2f})."
        elif self.event_type == "decision_taken":
            q = self.details.get("question", "action")
            a = self.details.get("action", "default")
            return f"D{self.day}: Decided {q}={a}."
        elif self.event_type == "reflection":
            return f"D{self.day}: [NARRATIVE REFLECTION] {self.details.get('text', '')}"
        return f"D{self.day}: {self.event_type}."


@dataclass
class AgentEpisodicMemory:
    """Episodic memory store for a single agent."""
    agent_id: int
    events: List[MemoryEvent] = field(default_factory=list)
    rolling_summary: str = ""
    latest_reflection: Optional[str] = None

    def add_event(self, day: int, event_type: str, details: Optional[Dict[str, Any]] = None) -> None:
        self.events.append(MemoryEvent(day=day, event_type=event_type, details=details or {}))

    def build_summary(self, max_recent: int = 5) -> str:
        """Construct a rolling episodic summary focusing on recent events."""
        if not self.events:
            return "No prior notable epidemic events experienced."
        recent = self.events[-max_recent:]
        items = [ev.to_summary() for ev in recent]
        summary = " | ".join(items)
        if self.latest_reflection:
            summary = f"{summary} | Reflection: {self.latest_reflection}"
        self.rolling_summary = summary
        return summary


class AgentMemoryStore:
    """Manages individual episodic memories and persona summaries for all agents in the population."""

    def __init__(self, n_agents: int):
        self.n_agents = n_agents
        self.memories: Dict[int, AgentEpisodicMemory] = {}

    def get_or_create(self, agent_id: int) -> AgentEpisodicMemory:
        if agent_id not in self.memories:
            self.memories[agent_id] = AgentEpisodicMemory(agent_id=agent_id)
        return self.memories[agent_id]

    def get(self, agent_id: int, default: Optional[AgentEpisodicMemory] = None) -> Optional[AgentEpisodicMemory]:
        return self.memories.get(agent_id, default)

    def record_event(self, agent_id: int, day: int, event_type: str, details: Optional[Dict[str, Any]] = None) -> None:
        mem = self.get_or_create(agent_id)
        mem.add_event(day=day, event_type=event_type, details=details)

    def get_agent_persona_summary(self, pop: Any, idx: int) -> str:
        """Construct structured persona summary for agent index."""
        role = ROLE_NAMES.get(int(pop.household_role[idx]), "resident")
        inc = INCOME_NAMES.get(int(pop.income_band[idx]), "middle")
        routine = ROUTINE_NAMES.get(int(pop.routine_template[idx]), "standard")
        age = int(pop.age[idx])
        sex = "female" if pop.sex[idx] == 1 else "male"
        fin = float(pop.financial_buffer[idx])
        caregiver = bool(pop.caregiver[idx])
        trust = float(pop.trust[idx])
        risk_tol = float(pop.risk_tolerance[idx])
        has_comorb = bool(pop.risk_factor_bits[idx] > 0)

        area_str = pop.int_to_area_id.get(int(pop.area_id[idx]), f"A{int(pop.area_id[idx]):02d}")

        summary = (
            f"Resident ID #{int(pop.agent_id[idx])} ({age}yo {sex}, Area {area_str}): "
            f"Role={role}, Routine={routine}, Income={inc} (financial reserve={fin:.2f}). "
            f"Caregiver={caregiver}, Comorbidity={has_comorb}. "
            f"Institutional Trust={trust:.2f}, Risk Tolerance={risk_tol:.2f}."
        )
        return summary

    def get_individual_context(
        self,
        pop: Any,
        idx: int,
        situation_desc: str,
    ) -> str:
        """Full contextual prompt combining persona, episodic memory, and current situation."""
        persona = self.get_agent_persona_summary(pop, idx)
        mem = self.get_or_create(int(pop.agent_id[idx]))
        mem_summary = mem.build_summary()

        ctx = (
            f"--- RESIDENT CONTEXT ---\n"
            f"{persona}\n"
            f"Episodic Memory: {mem_summary}\n\n"
            f"--- SITUATION ---\n"
            f"{situation_desc}\n"
        )
        return ctx
