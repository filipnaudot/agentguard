"""Public API helpers for loading specifications and synthesizing guardrails."""

from __future__ import annotations

import sys
from pathlib import Path

import yaml

from agentguard.config import Spec
from agentguard.finite_synthesis import synthesize_finite_best_effort
from agentguard.guardrails import ActionModel, GuardrailSet, ProcessState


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
        strategy_guardrail = None
    elif spec.synthesis.mode == "centralized_best_effort":
        strategy_guardrail = synthesize_finite_best_effort(spec, compiled_actions, display_synthesis_progress)
    else:
        raise ValueError(f"Unsupported synthesis mode {spec.synthesis.mode!r}")
    return GuardrailSet(process_id=spec.process.id,
                        synthesis_mode=spec.synthesis.mode,
                        action_models=compiled_actions,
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
