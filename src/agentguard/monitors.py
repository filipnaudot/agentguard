"""Monitoring utilities for evaluating runtime behavior against guardrails."""

from agentguard.config import FactMap
from agentguard.guardrails import ActionGuardrail


def is_action_admissible(action_guardrail: ActionGuardrail,
                         proposed_controller: str,
                         current_state: str,
                         current_facts: FactMap) -> bool:
    return (proposed_controller in action_guardrail.controllers
            and action_guardrail.from_state == current_state
            and all(current_facts.get(fact_name) == required_value
                    for fact_name, required_value in action_guardrail.required_facts.items()))
