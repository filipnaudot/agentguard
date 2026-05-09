"""Public API helpers for loading specifications and synthesizing guardrails."""

from __future__ import annotations

from itertools import product
from pathlib import Path

import yaml

from agentguard.config import FactMap, Spec
from agentguard.guardrails import ActionModel, FactValuation, GuardrailSet, ProcessState


def load_spec(path: str) -> Spec:
    spec_path = Path(path)
    with spec_path.open("r", encoding="utf-8") as handle:
        raw_spec = yaml.safe_load(handle)

    if not isinstance(raw_spec, dict):
        raise ValueError(f"Expected mapping at the root of {path!r}.")

    return Spec.model_validate(raw_spec)


def synthesize_guardrails(spec: Spec) -> GuardrailSet:
    compiled_actions: dict[str, ActionModel] = {}
    policies_by_agent: dict[str, dict[tuple[ProcessState, FactValuation], frozenset[str]]] = {}
    rule_requirements = _collect_rule_requirements(spec)
    process_states = {state_name: ProcessState(state_name) for state_name in spec.states}
    fact_names = _collect_fact_names(spec)
    all_fact_valuations = _enumerate_fact_valuations(fact_names)

    for action in spec.actions:
        required_facts = dict(action.preconditions)
        required_facts.update(rule_requirements.get(action.id, {}))
        compiled = ActionModel(action_id=action.id,
                               from_state=process_states[action.from_state],
                               to_state=process_states[action.to_state],
                               required_facts=required_facts,
                               effects=dict(action.effects))
        compiled_actions[action.id] = compiled

    for agent in spec.agents:
        policy_by_situation: dict[tuple[ProcessState, FactValuation], frozenset[str]] = {}
        for process_state in process_states.values():
            for fact_valuation in all_fact_valuations:
                allowed_actions = frozenset(action_id
                                            for action_id in agent.available_actions
                                            if _is_action_allowed(compiled_actions[action_id], process_state, fact_valuation))
                policy_by_situation[(process_state, fact_valuation)] = allowed_actions
        policies_by_agent[agent.id] = policy_by_situation

    return GuardrailSet(process_id=spec.process.id,
                        synthesis_mode=spec.synthesis.mode,
                        action_models=compiled_actions,
                        policies_by_agent=policies_by_agent)


def _collect_rule_requirements(spec: Spec) -> dict[str, FactMap]:
    action_requirements: dict[str, FactMap] = {}
    for rule in spec.rules:
        action_requirements.setdefault(rule.forbidden.action, {}).update(rule.forbidden.unless)
    return action_requirements


def _collect_fact_names(spec: Spec) -> tuple[str, ...]:
    fact_names = set(spec.process.initial_facts)
    for action in spec.actions:
        fact_names.update(action.preconditions)
        fact_names.update(action.effects)
    for rule in spec.rules:
        fact_names.update(rule.forbidden.unless)
    return tuple(sorted(fact_names))


def _enumerate_fact_valuations(fact_names: tuple[str, ...]) -> tuple[FactValuation, ...]:
    if not fact_names:
        return (FactValuation.from_dict({}),)
    return tuple(FactValuation.from_dict(dict(zip(fact_names, truth_values)))
                 for truth_values in product([False, True], repeat=len(fact_names)))


def _is_action_allowed(action_model: ActionModel,
                       process_state: ProcessState,
                       fact_valuation: FactValuation) -> bool:
    return action_model.from_state == process_state and fact_valuation.satisfies(action_model.required_facts)
