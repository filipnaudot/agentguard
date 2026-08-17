"""Guardrail representations and related helper abstractions."""
from __future__ import annotations
from dataclasses import dataclass

from agentguard.config import FactMap


@dataclass(frozen=True)
class ProcessState:
    """A hashable process state."""
    name: str


@dataclass(frozen=True)
class FactValuation:
    """A hashable boolean valuation of process facts."""
    values: tuple[tuple[str, bool], ...]

    @classmethod
    def from_dict(cls, facts: FactMap) -> FactValuation:
        return cls(tuple(sorted(facts.items())))

    def to_dict(self) -> FactMap:
        return dict(self.values)

    def satisfies(self, required_facts: FactMap) -> bool:
        fact_lookup = self.to_dict()
        return all(fact_lookup.get(fact_name) == required_value for fact_name, required_value in required_facts.items())


@dataclass(frozen=True)
class ActionModel:
    """A compiled process action model."""
    action_id: str
    from_state: ProcessState
    to_state: ProcessState
    required_facts: FactMap
    effects: FactMap
    possible_outcomes: tuple[FactMap, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {"action_id": self.action_id,
                "from_state": self.from_state.name,
                "to_state": self.to_state.name,
                "required_facts": dict(self.required_facts),
                "effects": dict(self.effects),
                "possible_outcomes": [dict(outcome) for outcome in self.possible_outcomes]}


@dataclass(frozen=True)
class GuardrailSet:
    """A synthesized per-agent policy over process situations."""
    process_id: str
    synthesis_mode: str
    action_models: dict[str, ActionModel]
    policies_by_agent: dict[str, dict[tuple[ProcessState, FactValuation], frozenset[str]]]

    def to_dict(self) -> dict[str, object]:
        return {"process_id": self.process_id,
                "synthesis_mode": self.synthesis_mode,
                "action_models": {action_id: action_model.to_dict() for action_id, action_model in self.action_models.items()},
                "policies_by_agent": {agent: [{"state": process_state.name,
                                               "facts": fact_valuation.to_dict(),
                                               "allowed_actions": sorted(allowed_actions)}
                                              for (process_state, fact_valuation), allowed_actions in policy_by_situation.items()
                                              if allowed_actions]
                                      for agent, policy_by_situation in self.policies_by_agent.items()}}
