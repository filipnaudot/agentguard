import pytest
import yaml

from agentguard.config import Spec


@pytest.fixture
def uncertain_spec():
    routes = ["route_a", "route_b", "route_c", "route_d"]
    scenarios = [{"id": "all_available", "weight": 7, "outcomes": {route: {"available": True} for route in routes}}]
    scenarios += [{"id": f"{failed}_unavailable", "outcomes": {route: {"available": route not in {failed, "route_d"}} for route in routes}}
                  for failed in routes[:3]]
    return Spec.model_validate({
        "process": {"id": "uncertain_dispatch", "initial_state": "selection", "initial_facts": {"available": False},
                    "case_request": "Select an available route and complete dispatch.", "max_steps": 2},
        "states": ["selection", "result", "done", "failed"],
        "actions": [{"id": route, "from": "selection", "to": "result", "possible_outcomes": [{"available": True}, {"available": False}]}
                    for route in routes] + [{"id": "complete", "from": "result", "to": "done", "preconditions": {"available": True}},
                                            {"id": "defer", "from": "result", "to": "failed", "preconditions": {"available": False}}],
        "agents": [{"id": "operator", "available_actions": routes, "goals": ["done"]},
                   {"id": "coordinator", "available_actions": ["complete", "defer"], "goals": ["done"]}],
        "synthesis": {"mode": "centralized_best_effort", "environment_scenarios": scenarios},
    })


@pytest.fixture
def uncertain_case(uncertain_spec, tmp_path):
    directory = tmp_path / "uncertain/small"
    directory.mkdir(parents=True)
    agents = {"defaults": {"model": "test/model"},
              "agents": [{"id": agent.id, "system_prompt": "Complete dispatch. Take exactly one action by calling one tool.",
                          "tool_names": agent.available_actions} for agent in uncertain_spec.agents]}
    tools = {action.id: {"description": f"Execute {action.id}.", "response": {"message": action.id},
                        "outcome_responses": [{"message": "Available." if outcome["available"] else "Unavailable."}
                                              for outcome in action.possible_outcomes]} for action in uncertain_spec.actions}
    for filename, data in {"spec.yaml": uncertain_spec.model_dump(by_alias=True), "agents.yaml": agents, "tools.yaml": tools}.items():
        (directory / filename).write_text(yaml.safe_dump(data))
    return directory
