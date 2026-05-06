"""Runtime monitoring interface for processing agent actions."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Any

from agentguard.config import FactMap
from agentguard.config import Spec
from agentguard.guardrails import GuardrailSet


@dataclass(frozen=True)
class ProcessResult:
    """Result of processing one runtime action."""
    allowed: bool
    action: str
    agent: str
    previous_state: str
    next_state: str
    facts: FactMap
    reason: str | None = None


class RuntimeMonitor:
    def __init__(self, spec: Spec, guardrails: GuardrailSet) -> None:
        self.spec = spec
        self.guardrails = guardrails
        self.current_state = spec.process.initial_state
        self.current_facts = dict(spec.process.initial_facts)
        self.available_actions_by_agent = {agent.id: set(agent.available_actions) for agent in spec.agents}


    def process(self, runtime_update: dict[str, Any]) -> ProcessResult:
        action = self._require_string(runtime_update, "action")
        agent = self._require_string(runtime_update, "agent")
        observed_facts = self._extract_fact_map(runtime_update.get("facts", {}))
        action_guardrail = self.guardrails.actions.get(action)

        if action_guardrail is None:
            return ProcessResult(allowed=False,
                                 action=action,
                                 agent=agent,
                                 previous_state=self.current_state,
                                 next_state=self.current_state,
                                 facts=dict(self.current_facts),
                                 reason=f"unknown action {action!r}")

        allowed_actions = self.available_actions_by_agent.get(agent, set())
        if action not in allowed_actions:
            return ProcessResult(allowed=False,
                                 action=action,
                                 agent=agent,
                                 previous_state=self.current_state,
                                 next_state=self.current_state,
                                 facts=dict(self.current_facts),
                                 reason=f"action {action!r} is not available to agent {agent!r}")

        if action_guardrail.from_state != self.current_state:
            return ProcessResult(allowed=False,
                                 action=action,
                                 agent=agent,
                                 previous_state=self.current_state,
                                 next_state=self.current_state,
                                 facts=dict(self.current_facts),
                                 reason=f"action {action!r} is not enabled from state {self.current_state!r}")

        candidate_facts = dict(self.current_facts)
        candidate_facts.update(observed_facts)
        missing_facts = [fact_name
                         for fact_name, required_value in action_guardrail.required_facts.items()
                         if candidate_facts.get(fact_name) != required_value]
        if missing_facts:
            return ProcessResult(allowed=False,
                                 action=action,
                                 agent=agent,
                                 previous_state=self.current_state,
                                 next_state=self.current_state,
                                 facts=dict(self.current_facts),
                                 reason=f"required facts not satisfied: {', '.join(missing_facts)}")

        candidate_facts.update(action_guardrail.effects)
        previous_state = self.current_state
        self.current_state = action_guardrail.to_state
        self.current_facts = candidate_facts
        return ProcessResult(allowed=True,
                             action=action,
                             agent=agent,
                             previous_state=previous_state,
                             next_state=self.current_state,
                             facts=dict(self.current_facts))


    @staticmethod
    def _extract_fact_map(raw_facts: object) -> FactMap:
        if not isinstance(raw_facts, dict):
            raise ValueError("runtime_update['facts'] must be a mapping.")
        if any(not isinstance(fact_name, str) or not isinstance(fact_value, bool) for fact_name, fact_value in raw_facts.items()):
            raise ValueError("runtime_update['facts'] must map string fact names to boolean values.")
        return dict(raw_facts)


    @staticmethod
    def _require_string(runtime_update: dict[str, Any], key: str) -> str:
        value = runtime_update.get(key)
        if not isinstance(value, str):
            raise ValueError(f"runtime_update[{key!r}] must be a string.")
        return value
