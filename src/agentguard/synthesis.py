"""Public API helpers for loading specifications and synthesizing guardrails."""

from __future__ import annotations

from itertools import product
from pathlib import Path
import sys

import yaml

from agentguard.config import FactMap, Spec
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
    compiled_actions: dict[str, ActionModel] = {}
    policies_by_agent: dict[str, dict[tuple[ProcessState, FactValuation], frozenset[str]]] = {}
    process_states = {state_name: ProcessState(state_name) for state_name in spec.states}
    fact_names = _collect_fact_names(spec)
    all_fact_valuations = _enumerate_fact_valuations(fact_names)
    policy_situation_count = len(spec.agents) * len(process_states) * len(all_fact_valuations)
    total_work = spec.process.max_steps + policy_situation_count
    completed_work = 0
    display_synthesis_progress(completed_work, total_work)

    for action in spec.actions:
        compiled = ActionModel(action_id=action.id,
                               from_state=process_states[action.from_state],
                               to_state=process_states[action.to_state],
                               required_facts=dict(action.preconditions),
                               effects=dict(action.effects),
                               possible_outcomes=tuple(dict(outcome) for outcome in action.possible_outcomes))
        compiled_actions[action.id] = compiled

    winning_situations, _ = _winning_situations(spec, compiled_actions)
    completed_work = spec.process.max_steps
    display_synthesis_progress(completed_work, total_work)

    for agent in spec.agents:
        policy_by_situation: dict[tuple[ProcessState, FactValuation], frozenset[str]] = {}
        for process_state in process_states.values():
            for fact_valuation in all_fact_valuations:
                allowed_actions = _allowed_actions(spec, agent.id, compiled_actions, winning_situations, process_state, fact_valuation)
                policy_by_situation[(process_state, fact_valuation)] = allowed_actions
                completed_work += 1
                display_synthesis_progress(completed_work, total_work)
        policies_by_agent[agent.id] = policy_by_situation

    return GuardrailSet(process_id=spec.process.id,
                        synthesis_mode=spec.synthesis.mode,
                        action_models=compiled_actions,
                        policies_by_agent=policies_by_agent)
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


def _allowed_actions(spec: Spec,
                     agent_id: str,
                     action_models: dict[str, ActionModel],
                     winning_situations: set[tuple[ProcessState, FactValuation]],
                     process_state: ProcessState,
                     fact_valuation: FactValuation) -> frozenset[str]:
    agent = next(agent for agent in spec.agents if agent.id == agent_id)
    locally_allowed_actions = [action_id
                               for action_id in agent.available_actions
                               if _is_action_allowed(action_models[action_id], process_state, fact_valuation)]
    if spec.synthesis.mode == "basic":
        return frozenset(locally_allowed_actions)
    if spec.synthesis.mode != "centralized_best_effort":
        raise ValueError(f"Unsupported synthesis mode {spec.synthesis.mode!r}")
    strategic_actions = [action_id
                         for action_id in locally_allowed_actions
                         if all(next_situation in winning_situations
                                for next_situation in _next_situations(action_models[action_id], fact_valuation))]
    return frozenset(strategic_actions or locally_allowed_actions)


def _winning_situations(spec: Spec,
                       action_models: dict[str, ActionModel]) -> tuple[set[tuple[ProcessState, FactValuation]], int]:
    fact_names = _collect_fact_names(spec)
    all_fact_valuations = _enumerate_fact_valuations(fact_names)
    process_states = {state_name: ProcessState(state_name) for state_name in spec.states}
    winning_situations = {(process_state, fact_valuation)
                          for process_state in process_states.values()
                          for fact_valuation in all_fact_valuations
                          if _goals_satisfied(spec, process_state, fact_valuation)}
    for iteration in range(1, spec.process.max_steps + 1):
        expanded_winning_situations = set(winning_situations)
        for process_state in process_states.values():
            for fact_valuation in all_fact_valuations:
                for action_model in action_models.values():
                    if _is_action_allowed(action_model, process_state, fact_valuation) and all(
                            next_situation in winning_situations for next_situation in _next_situations(action_model, fact_valuation)):
                        expanded_winning_situations.add((process_state, fact_valuation))
        if expanded_winning_situations == winning_situations:
            return winning_situations, iteration
        winning_situations = expanded_winning_situations
    return winning_situations, spec.process.max_steps


def _next_situations(action_model: ActionModel, fact_valuation: FactValuation) -> tuple[tuple[ProcessState, FactValuation], ...]:
    base_facts = fact_valuation.to_dict()
    base_facts.update(action_model.effects)
    possible_outcomes = action_model.possible_outcomes or ({},)
    return tuple((action_model.to_state, FactValuation.from_dict(base_facts | outcome)) for outcome in possible_outcomes)


def _goals_satisfied(spec: Spec, process_state: ProcessState, fact_valuation: FactValuation) -> bool:
    facts = fact_valuation.to_dict()
    for agent in spec.agents:
        for goal in agent.goals:
            if isinstance(goal, str):
                if process_state.name != goal and facts.get(goal) is not True:
                    return False
            elif (goal.state is not None and process_state.name != goal.state) or not fact_valuation.satisfies(goal.facts):
                return False
    return True
