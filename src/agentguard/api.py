"""Public API helpers for loading specifications and synthesizing guardrails."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

import yaml

from agentguard.config import FactMap, Spec
from agentguard.guardrails import ActionGuardrail, GuardrailSet


def load_spec(path: str) -> Spec:
    spec_path = Path(path)
    with spec_path.open("r", encoding="utf-8") as handle:
        raw_spec = yaml.safe_load(handle)

    if not isinstance(raw_spec, dict):
        raise ValueError(f"Expected mapping at the root of {path!r}.")

    return Spec.model_validate(raw_spec)


def synthesize_guardrails(spec: Spec) -> GuardrailSet:
    compiled_actions: dict[str, ActionGuardrail] = {}
    enabled_actions: defaultdict[str, list[str]] = defaultdict(list)
    rule_requirements = _collect_rule_requirements(spec)

    for action in spec.actions:
        required_facts = dict(action.preconditions)
        required_facts.update(rule_requirements.get(action.id, {}))
        compiled = ActionGuardrail(action_id=action.id,
                                   controllers=tuple(action.controllers),
                                   from_state=action.from_state,
                                   to_state=action.to_state,
                                   required_facts=required_facts,
                                   effects=dict(action.effects))
        compiled_actions[action.id] = compiled
        enabled_actions[action.from_state].append(action.id)

    enabled_actions_by_state = {
        state: tuple(enabled_actions.get(state, []))
        for state in spec.states
    }
    return GuardrailSet(process_id=spec.process.id,
                        synthesis_mode=spec.synthesis.mode,
                        actions=compiled_actions,
                        enabled_actions_by_state=enabled_actions_by_state)


def _collect_rule_requirements(spec: Spec) -> dict[str, FactMap]:
    action_requirements: defaultdict[str, FactMap] = defaultdict(dict)
    for rule in spec.rules:
        action_requirements[rule.forbidden.action].update(rule.forbidden.unless)
    return dict(action_requirements)
