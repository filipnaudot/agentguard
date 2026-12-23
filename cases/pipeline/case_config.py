"""Case authoring schema and declarative simulated tools."""

from collections.abc import Callable
from copy import deepcopy
from pathlib import Path
from typing import Any

import yaml
from autom8 import ToolResult
from autom8 import load_agent_config as load_python_agent_config
from pydantic import BaseModel, ConfigDict, Field, model_validator

from agentguard.config import ActionSpec, Spec
from cases.pipeline.case_store import case_store
from cases.pipeline.tool_gateway import tool_gateway



class ToolSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    description: str = Field(min_length=1)
    response: dict[str, Any]
    outcome_responses: list[dict[str, Any]] = Field(default_factory=list)



class CaseDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    spec: Spec
    prompts: dict[str, str]
    tools: dict[str, ToolSpec]

    @model_validator(mode="after")
    def validate_bundle(self) -> "CaseDraft":
        spec = self.spec
        validate_spec_structure(spec)
        if set(self.prompts) != {agent.id for agent in spec.agents} or not all(prompt.strip() for prompt in self.prompts.values()):
            raise ValueError("Provide one nonempty prompt for each agent.")
        if set(self.tools) != {action.id for action in spec.actions}:
            raise ValueError("Provide exactly one tool for each action.")
        if any(action.possible_outcomes for action in spec.actions) and not spec.synthesis.environment_scenarios:
            raise ValueError("Uncertain cases require explicit environment scenarios for execution.")
        for action in spec.actions:
            tool = self.tools[action.id]
            if len(tool.outcome_responses) != len(action.possible_outcomes):
                raise ValueError(f"Tool {action.id!r} needs one outcome response per possible outcome, in the same order.")
            if any("facts" in response or "guardrail_blocked" in response for response in [tool.response, *tool.outcome_responses]):
                raise ValueError("Tool responses cannot override runtime facts or guardrail decisions.")
        return self



def validate_spec_structure(spec: Spec) -> None:
    for label, identifiers in [("state", spec.states), ("action", [action.id for action in spec.actions]),
                               ("agent", [agent.id for agent in spec.agents])]:
        if len(identifiers) != len(set(identifiers)):
            raise ValueError(f"Duplicate {label} identifiers.")
    if not spec.process.case_request.strip() or spec.synthesis.mode != "centralized_best_effort":
        raise ValueError("Cases require a case_request and centralized_best_effort synthesis.")
    for state in {action.from_state for action in spec.actions}:
        owners = {agent.id for agent in spec.agents for action in spec.actions
                  if action.from_state == state and action.id in agent.available_actions}
        if len(owners) != 1:
            raise ValueError(f"State {state!r} must have exactly one acting agent.")
    owned_actions = [action_id for agent in spec.agents for action_id in agent.available_actions]
    if set(owned_actions) != {action.id for action in spec.actions} or len(owned_actions) != len(spec.actions):
        raise ValueError("Every action must have exactly one owner and appear once in its action list.")
    declared_facts = set(spec.process.initial_facts)
    for action in spec.actions:
        used_facts = set(action.preconditions) | set(action.effects) | {name for outcome in action.possible_outcomes for name in outcome}
        if not used_facts <= declared_facts:
            raise ValueError(f"Action {action.id!r} uses undeclared facts: {sorted(used_facts - declared_facts)}")
    for agent in spec.agents:
        for goal in agent.goals:
            if isinstance(goal, str):
                if goal not in declared_facts and goal not in spec.states:
                    raise ValueError(f"Unknown goal {goal!r}.")
            elif not set(goal.facts) <= declared_facts:
                raise ValueError(f"Agent {agent.id!r} has a goal using undeclared facts.")


def make_tool(action: ActionSpec, tool_spec: ToolSpec) -> Callable[[], ToolResult]:
    def execute() -> ToolResult:
        def response() -> dict[str, Any]:
            result = deepcopy(tool_spec.response)
            if action.possible_outcomes:
                outcome = case_store.environment_outcomes[action.id]
                result.update(deepcopy(tool_spec.outcome_responses[action.possible_outcomes.index(outcome)]))
                result["facts"] = dict(outcome)
            return result

        return tool_gateway.execute(action.id, response)

    execute.__name__ = action.id
    execute.__doc__ = tool_spec.description
    return execute


def load_agent_config(path: str, agent_id: str) -> dict[str, Any]:
    agent_path = Path(path)
    tools_path = agent_path.with_name("tools.yaml")
    if not tools_path.exists():
        return load_python_agent_config(path, agent_id=agent_id)
    configuration = yaml.safe_load(agent_path.read_text(encoding="utf-8"))
    spec = Spec.model_validate(yaml.safe_load(agent_path.with_name("spec.yaml").read_text(encoding="utf-8")))
    draft = CaseDraft(title=spec.process.id, summary=spec.process.case_request, spec=spec,
                      prompts={agent["id"]: agent["system_prompt"] for agent in configuration["agents"]},
                      tools=yaml.safe_load(tools_path.read_text(encoding="utf-8")))
    agent = next(agent for agent in spec.agents if agent.id == agent_id)
    actions = {action.id: action for action in spec.actions}
    return {"id": agent_id, **configuration["defaults"], "system_prompt": draft.prompts[agent_id],
            "tool_registry": {action_id: make_tool(actions[action_id], draft.tools[action_id]) for action_id in agent.available_actions}}
