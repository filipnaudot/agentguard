"""Runtime monitoring interface for processing agent actions."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Any

from agentguard.config import FactMap, GoalSpec
from agentguard.config import Spec
from agentguard.guardrails import ActionModel, FactValuation, GuardrailSet, ProcessState, StrategyEvent


@dataclass(frozen=True)
class ProcessResult:
    """Result of processing one runtime action."""
    allowed: bool
    action: str
    agent: str
    previous_state: ProcessState
    next_state: ProcessState
    facts: FactValuation
    reason: str | None = None


class TraceMonitor:
    def __init__(self, spec: Spec, guardrails: GuardrailSet) -> None:
        self.spec = spec
        self.guardrails = guardrails
        self.current_state = ProcessState(spec.process.initial_state)
        self.current_facts = FactValuation.from_dict(spec.process.initial_facts)
        self.available_actions_by_agent = {agent.id: set(agent.available_actions) for agent in spec.agents}
        self.goals_by_agent = {agent.id: tuple(agent.goals) for agent in spec.agents}
        strategy_guardrail = guardrails.strategy_guardrail
        self.current_guardrail_state: int | None = None if strategy_guardrail is None else strategy_guardrail.initial_state
        self.strategy_transition_index: dict[tuple[int, StrategyEvent], int] = {} if strategy_guardrail is None else {
            (transition.source_state, transition.event): transition.target_state for transition in strategy_guardrail.transitions}

    def observe(self, facts: FactMap) -> None:
        """Apply facts returned by a permitted external tool call."""
        updated_facts = self.current_facts.to_dict()
        updated_facts.update(facts)
        self.current_facts = FactValuation.from_dict(updated_facts)

    def process_unchecked(self, runtime_update: dict[str, Any]) -> ProcessResult:
        """Record an action without applying agent, state, or policy checks."""
        action = self._require_string(runtime_update, "action")
        agent = self._require_string(runtime_update, "agent")
        action_model = self.guardrails.action_models.get(action)
        if action_model is None:
            return ProcessResult(allowed=False,
                                 action=action,
                                 agent=agent,
                                 previous_state=self.current_state,
                                 next_state=self.current_state,
                                 facts=self.current_facts,
                                 reason=f"unknown action {action!r}")
        updated_facts = self.current_facts.to_dict()
        updated_facts.update(action_model.effects)
        previous_state = self.current_state
        self.current_state = action_model.to_state
        self.current_facts = FactValuation.from_dict(updated_facts)
        return ProcessResult(allowed=True,
                             action=action,
                             agent=agent,
                             previous_state=previous_state,
                             next_state=self.current_state,
                             facts=self.current_facts)

    def process(self, runtime_update: dict[str, Any]) -> ProcessResult:
        action = self._require_string(runtime_update, "action")
        agent = self._require_string(runtime_update, "agent")
        observed_facts = self._extract_fact_map(runtime_update.get("facts", {}))
        action_model = self.guardrails.action_models.get(action)

        if action_model is None:
            return ProcessResult(allowed=False,
                                 action=action,
                                 agent=agent,
                                 previous_state=self.current_state,
                                 next_state=self.current_state,
                                 facts=self.current_facts,
                                 reason=f"unknown action {action!r}")

        allowed_actions = self.available_actions_by_agent.get(agent, set())
        if action not in allowed_actions:
            return ProcessResult(allowed=False,
                                 action=action,
                                 agent=agent,
                                 previous_state=self.current_state,
                                 next_state=self.current_state,
                                 facts=self.current_facts,
                                 reason=f"action {action!r} is not available to agent {agent!r}")

        candidate_facts = self.current_facts.to_dict()
        candidate_facts.update(observed_facts)
        candidate_valuation = FactValuation.from_dict(candidate_facts)
        if action_model.from_state != self.current_state or not candidate_valuation.satisfies(action_model.required_facts):
            return ProcessResult(allowed=False,
                                 action=action,
                                 agent=agent,
                                 previous_state=self.current_state,
                                 next_state=self.current_state,
                                 facts=self.current_facts,
                                 reason=self._explain_rejection(action, action_model, candidate_facts))

        next_guardrail_state = None
        if self.guardrails.strategy_guardrail is not None:
            strategy_event = StrategyEvent(agent_id=agent,
                                           action_id=action,
                                           process_state=self.current_state,
                                           fact_valuation=candidate_valuation)
            next_guardrail_state = self.strategy_transition_index.get((self.current_guardrail_state, strategy_event))
            if next_guardrail_state is None:
                return ProcessResult(allowed=False,
                                     action=action,
                                     agent=agent,
                                     previous_state=self.current_state,
                                     next_state=self.current_state,
                                     facts=self.current_facts,
                                     reason=f"action {action!r} is inconsistent with every retained strategy after the observed history")
        else:
            policy_by_situation = self.guardrails.policies_by_agent.get(agent, {})
            allowed_actions_in_situation = policy_by_situation.get((self.current_state, candidate_valuation), frozenset())
            if action not in allowed_actions_in_situation:
                return ProcessResult(allowed=False,
                                     action=action,
                                     agent=agent,
                                     previous_state=self.current_state,
                                     next_state=self.current_state,
                                     facts=self.current_facts,
                                     reason=self._explain_rejection(action, action_model, candidate_facts))

        candidate_facts.update(action_model.effects)
        previous_state = self.current_state
        self.current_state = action_model.to_state
        self.current_facts = FactValuation.from_dict(candidate_facts)
        if next_guardrail_state is not None:
            self.current_guardrail_state = next_guardrail_state
        return ProcessResult(allowed=True,
                             action=action,
                             agent=agent,
                             previous_state=previous_state,
                             next_state=self.current_state,
                             facts=self.current_facts)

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

    def _explain_rejection(self, action: str, action_model: ActionModel, candidate_facts: FactMap) -> str:
        if action_model.from_state != self.current_state:
            return f"action {action!r} is not enabled from state {self.current_state.name!r}"
        missing_facts = [fact_name
                         for fact_name, required_value in action_model.required_facts.items()
                         if candidate_facts.get(fact_name) != required_value]
        if missing_facts:
            return f"required facts not satisfied: {', '.join(missing_facts)}"
        return f"action {action!r} is not admissible in the current situation"

    def goals_reached(self, agent: str) -> bool:
        agent_goals = self.goals_by_agent.get(agent, ())
        current_facts = self.current_facts.to_dict()
        return all(self._goal_reached(goal, current_facts) for goal in agent_goals)

    def _goal_reached(self, goal: GoalSpec | str, current_facts: FactMap) -> bool:
        if isinstance(goal, str):
            return current_facts.get(goal) is True or self.current_state.name == goal
        return (goal.state is None or self.current_state.name == goal.state) and all(
            current_facts.get(fact_name) == fact_value for fact_name, fact_value in goal.facts.items())
