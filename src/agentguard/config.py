"""Configuration structures and helpers for AgentGuard specifications."""
from __future__ import annotations
from pydantic import BaseModel, ConfigDict, Field, model_validator


FactMap = dict[str, bool]


class ProcessSpec(BaseModel):
    """Top-level process metadata and initial state."""
    model_config = ConfigDict(frozen=True)
    id: str
    initial_state: str
    initial_facts: FactMap = Field(default_factory=dict)


class ActionSpec(BaseModel):
    """A controllable process action and its state transition."""
    model_config = ConfigDict(frozen=True, populate_by_name=True)
    id: str
    controllers: list[str]
    from_state: str = Field(alias="from")
    to_state: str = Field(alias="to")
    preconditions: FactMap = Field(default_factory=dict)
    effects: FactMap = Field(default_factory=dict)


class ForbiddenActionSpec(BaseModel):
    """A condition under which an action is forbidden."""
    model_config = ConfigDict(frozen=True)
    action: str
    unless: FactMap = Field(default_factory=dict)


class RuleSpec(BaseModel):
    """A process rule constraining when an action may occur."""
    model_config = ConfigDict(frozen=True)
    id: str
    forbidden: ForbiddenActionSpec


class AgentSpec(BaseModel):
    """An autonomous participant with a control surface and goals."""
    model_config = ConfigDict(frozen=True)
    id: str
    controls: list[str]
    goals: list[str]


class SynthesisSpec(BaseModel):
    """Configuration for the guardrail synthesis strategy."""
    model_config = ConfigDict(frozen=True)
    mode: str


class Spec(BaseModel):
    """Validated AgentGuard specification."""
    model_config = ConfigDict(frozen=True)
    schema_version: str
    process: ProcessSpec
    states: list[str]
    actions: list[ActionSpec]
    rules: list[RuleSpec] = Field(default_factory=list)
    agents: list[AgentSpec]
    synthesis: SynthesisSpec

    @model_validator(mode="after")
    def validate_references(self) -> Spec:
        state_set = set(self.states)
        action_ids = {action.id for action in self.actions}
        agent_ids = {agent.id for agent in self.agents}

        if self.process.initial_state not in state_set:
            raise ValueError(f"process.initial_state {self.process.initial_state!r} is not declared in states")

        for action in self.actions:
            if action.from_state not in state_set:
                raise ValueError(f"action {action.id!r} references unknown from state")
            if action.to_state not in state_set:
                raise ValueError(f"action {action.id!r} references unknown to state")
            unknown_controllers = [controller for controller in action.controllers if controller not in agent_ids]
            if unknown_controllers:
                raise ValueError(f"action {action.id!r} references unknown controllers: {', '.join(unknown_controllers)}")

        for rule in self.rules:
            if rule.forbidden.action not in action_ids:
                raise ValueError(f"rule {rule.id!r} references unknown action")

        for agent in self.agents:
            unknown_actions = [action_id for action_id in agent.controls if action_id not in action_ids]
            if unknown_actions:
                raise ValueError(f"agent {agent.id!r} controls unknown actions: {', '.join(unknown_actions)}")

        return self
