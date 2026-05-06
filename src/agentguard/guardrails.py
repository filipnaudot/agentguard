"""Guardrail representations and related helper abstractions."""
from __future__ import annotations
from dataclasses import dataclass

from agentguard.config import FactMap


@dataclass(frozen=True)
class ActionGuardrail:
    """A compiled admissibility rule for one action."""
    action_id: str
    controllers: tuple[str, ...]
    from_state: str
    to_state: str
    required_facts: FactMap
    effects: FactMap


@dataclass(frozen=True)
class GuardrailSet:
    """A synthesized set of finite-state action guardrails."""
    process_id: str
    synthesis_mode: str
    actions: dict[str, ActionGuardrail]
    enabled_actions_by_state: dict[str, tuple[str, ...]]
