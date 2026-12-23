"""Configuration structures and helpers for AgentGuard specifications."""
from __future__ import annotations
from pydantic import BaseModel, ConfigDict, Field, model_validator


FactMap = dict[str, bool]


class ProcessSpec(BaseModel):
    """Top-level process metadata and initial state."""
    model_config = ConfigDict(frozen=True)
    id: str
    initial_state: str
    case_request: str = ""
    initial_facts: FactMap = Field(default_factory=dict)
    max_steps: int = 20


class ActionSpec(BaseModel):
    """A controllable process action and its state transition."""
    model_config = ConfigDict(frozen=True, populate_by_name=True)
    id: str
    from_state: str = Field(alias="from")
    to_state: str = Field(alias="to")
    preconditions: FactMap = Field(default_factory=dict)
    effects: FactMap = Field(default_factory=dict)
    possible_outcomes: list[FactMap] = Field(default_factory=list)


class GoalSpec(BaseModel):
    """A success condition that must hold at some point in a process."""
    model_config = ConfigDict(frozen=True)
    state: str | None = None
    facts: FactMap = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_goal(self) -> GoalSpec:
        if self.state is None and not self.facts:
            raise ValueError("goal must specify state or facts")
        return self


class AgentSpec(BaseModel):
    """An autonomous participant with a control surface and goals."""
    model_config = ConfigDict(frozen=True)
    id: str
    available_actions: list[str]
    goals: list[GoalSpec | str]


class EnvironmentScenarioSpec(BaseModel):
    """One deterministic resolution of all uncertain action outcomes, with an evaluation-only weight."""
    model_config = ConfigDict(frozen=True)
    id: str
    outcomes: dict[str, FactMap]
    weight: float = Field(default=1.0, gt=0, allow_inf_nan=False)


class SynthesisSpec(BaseModel):
    """Configuration for the guardrail synthesis strategy."""
    model_config = ConfigDict(frozen=True)
    mode: str
    environment_scenarios: list[EnvironmentScenarioSpec] = Field(default_factory=list)


class Spec(BaseModel):
    """Validated AgentGuard specification."""
    model_config = ConfigDict(frozen=True)
    process: ProcessSpec
    states: list[str]
    actions: list[ActionSpec]
    agents: list[AgentSpec]
    synthesis: SynthesisSpec

    @model_validator(mode="after")
    def validate_references(self) -> Spec:
        state_set = set(self.states)
        action_ids = {action.id for action in self.actions}
        if self.process.initial_state not in state_set:
            raise ValueError(f"process.initial_state {self.process.initial_state!r} is not declared in states")

        for action in self.actions:
            if action.from_state not in state_set:
                raise ValueError(f"action {action.id!r} references unknown from state")
            if action.to_state not in state_set:
                raise ValueError(f"action {action.id!r} references unknown to state")

        for agent in self.agents:
            unknown_actions = [action_id for action_id in agent.available_actions if action_id not in action_ids]
            if unknown_actions:
                raise ValueError(f"agent {agent.id!r} references unknown available_actions: {', '.join(unknown_actions)}")
            for goal in agent.goals:
                if isinstance(goal, GoalSpec) and goal.state is not None and goal.state not in state_set:
                    raise ValueError(f"agent {agent.id!r} goal references unknown state {goal.state!r}")
                
        actions_by_id = {action.id: action for action in self.actions}
        uncertain_action_ids = {action.id for action in self.actions if action.possible_outcomes}
        for environment_scenario in self.synthesis.environment_scenarios:
            scenario_action_ids = set(environment_scenario.outcomes)
            if scenario_action_ids != uncertain_action_ids:
                missing_actions = sorted(uncertain_action_ids - scenario_action_ids)
                extra_actions = sorted(scenario_action_ids - uncertain_action_ids)
                raise ValueError(f"environment scenario {environment_scenario.id!r} must define every uncertain action; "
                                 f"missing={missing_actions}, extra={extra_actions}")
            for action_id, outcome in environment_scenario.outcomes.items():
                if outcome not in actions_by_id[action_id].possible_outcomes:
                    raise ValueError(f"environment scenario {environment_scenario.id!r} contains an undeclared outcome for {action_id!r}")
        if self.process.max_steps < 1:
            raise ValueError("process.max_steps must be at least 1")
        return self
