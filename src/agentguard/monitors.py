"""Monitoring utilities for evaluating runtime behavior against guardrails."""

from agentguard.config import FactMap
from agentguard.config import Spec
from agentguard.guardrails import GuardrailSet


def is_action_admissible(agent: str,
                         action: str,
                         spec: Spec,
                         guardrails: GuardrailSet,
                         current_state: str,
                         current_facts: FactMap) -> bool:
    action_guardrail = guardrails.actions.get(action)
    if action_guardrail is None:
        return False

    available_actions_by_agent = {agent.id: set(agent.available_actions) for agent in spec.agents}
    allowed_actions = available_actions_by_agent.get(agent, set())
    return (action in allowed_actions
            and action_guardrail.from_state == current_state
            and all(current_facts.get(fact_name) == required_value
                    for fact_name, required_value in action_guardrail.required_facts.items()))
