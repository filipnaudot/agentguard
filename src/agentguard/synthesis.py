"""Public API helpers for loading specifications and synthesizing guardrails."""

from __future__ import annotations

import sys
from itertools import product
from pathlib import Path

import yaml

from agentguard.config import Spec
from agentguard.finite_synthesis import synthesize_finite_best_effort
from agentguard.guardrails import ActionModel, FactValuation, GuardrailSet, ProcessState


def display_synthesis_progress(completed: int, total: int) -> None:
    """Update a single terminal line with synthesis progress."""
    print(f"\rSynthesizing guardrails: {completed}/{total}", end="", file=sys.stderr, flush=True)
    if completed == total:
        print(file=sys.stderr, flush=True)


def load_spec(path: str) -> Spec:
    spec_path = Path(path)
    with spec_path.open("r", encoding="utf-8") as handle:
        raw_spec = yaml.safe_load(handle)
    if not isinstance(raw_spec, dict):
        raise ValueError(f"Expected mapping at the root of {path!r}.")
    return Spec.model_validate(raw_spec)


def synthesize_guardrails(spec: Spec) -> GuardrailSet:
    compiled_actions = _compile_actions(spec)
    if spec.synthesis.mode == "basic":
        policies_by_agent = _synthesize_basic_policies(spec, compiled_actions)
        strategy_guardrail = None
    elif spec.synthesis.mode == "centralized_best_effort":
        policies_by_agent = {}
        strategy_guardrail = synthesize_finite_best_effort(spec, compiled_actions, display_synthesis_progress)
    else:
        raise ValueError(f"Unsupported synthesis mode {spec.synthesis.mode!r}")
    return GuardrailSet(process_id=spec.process.id,
                        synthesis_mode=spec.synthesis.mode,
                        action_models=compiled_actions,
                        policies_by_agent=policies_by_agent,
                        strategy_guardrail=strategy_guardrail)


def _compile_actions(spec: Spec) -> dict[str, ActionModel]:
    process_states = {state_name: ProcessState(state_name) for state_name in spec.states}
    compiled_actions: dict[str, ActionModel] = {}
    for action in spec.actions:
        compiled = ActionModel(action_id=action.id,
                               from_state=process_states[action.from_state],
                               to_state=process_states[action.to_state],
                               required_facts=dict(action.preconditions),
                               effects=dict(action.effects),
                               possible_outcomes=tuple(dict(outcome) for outcome in action.possible_outcomes))
        compiled_actions[action.id] = compiled
    return compiled_actions


def _synthesize_basic_policies(spec: Spec,
                               compiled_actions: dict[str, ActionModel]) -> dict[str, dict[tuple[ProcessState, FactValuation], frozenset[str]]]:
    process_states = {state_name: ProcessState(state_name) for state_name in spec.states}
    all_fact_valuations = _enumerate_fact_valuations(_collect_fact_names(spec))
    policies_by_agent: dict[str, dict[tuple[ProcessState, FactValuation], frozenset[str]]] = {}
    total_work = len(spec.agents) * len(process_states) * len(all_fact_valuations)
    completed_work = 0
    display_synthesis_progress(completed_work, total_work)
    for agent in spec.agents:
        policy_by_situation: dict[tuple[ProcessState, FactValuation], frozenset[str]] = {}
        for process_state in process_states.values():
            for fact_valuation in all_fact_valuations:
                allowed_actions = frozenset(action_id
                                            for action_id in agent.available_actions
                                            if _is_action_allowed(compiled_actions[action_id], process_state, fact_valuation))
                policy_by_situation[(process_state, fact_valuation)] = allowed_actions
                completed_work += 1
                display_synthesis_progress(completed_work, total_work)
        policies_by_agent[agent.id] = policy_by_situation
    return policies_by_agent


def _collect_fact_names(spec: Spec) -> tuple[str, ...]:
    fact_names = set(spec.process.initial_facts)
    for action in spec.actions:
        fact_names.update(action.preconditions)
        fact_names.update(action.effects)
        for outcome in action.possible_outcomes:
            fact_names.update(outcome)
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
