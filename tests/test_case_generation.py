import csv
import json
import sys
from copy import deepcopy
from inspect import signature
from types import SimpleNamespace

import pytest
import yaml
from autom8 import Agent
from pydantic import ValidationError

from cases.pipeline import benchmark, generate
from cases.pipeline.case_config import CaseDraft, load_agent_config


@pytest.fixture
def draft_data():
    actions = [{"id": f"prepare_{stage}_{choice}", "from": f"stage_{stage}", "to": f"stage_{stage + 1}"}
               for stage in range(3) for choice in range(2)]
    actions += [{"id": f"commit_{choice}", "from": "stage_3", "to": "done", "possible_outcomes": [{"ready": True}, {"ready": False}]}
                for choice in range(2)]
    spec = {"process": {"id": "recovery", "initial_state": "stage_0", "initial_facts": {"ready": False},
                         "max_steps": 4, "case_request": "Recover the service within the approved window."},
            "states": ["stage_0", "stage_1", "stage_2", "stage_3", "done"], "actions": actions,
            "agents": [{"id": "operator", "available_actions": [action["id"] for action in actions], "goals": [{"facts": {"ready": True}}]}],
            "synthesis": {"mode": "centralized_best_effort", "environment_scenarios": [
                {"id": f"allocation_{scenario}", "outcomes": {f"commit_{choice}": {"ready": scenario == choice} for choice in range(2)}}
                for scenario in range(2)]}}
    tools = {action["id"]: {"description": "Prepare a recovery package.", "response": {"status": "Prepared"}} for action in actions}
    for choice in range(2):
        tools[f"commit_{choice}"] = {"description": "Commit the window and request capacity.", "response": {"request": "Committed"},
                                      "outcome_responses": [{"allocation": "Confirmed"}, {"allocation": "Unavailable"}]}
    return {"title": "Service recovery", "summary": "Restore the service before the cutoff.", "spec": spec,
            "prompts": {"operator": "Recover the service. Take exactly one action by calling one tool."}, "tools": tools}


@pytest.mark.parametrize("defect", ["tool_missing", "prompt_missing", "duplicate_action", "unowned_action", "ambiguous_owner",
                                   "undeclared_fact", "missing_scenarios", "missing_outcome_response", "response_facts"])
def test_inconsistent_drafts_are_rejected(draft_data, defect):
    if defect == "tool_missing":
        draft_data["tools"].pop("prepare_0_0")
    elif defect == "prompt_missing":
        draft_data["prompts"] = {}
    elif defect == "duplicate_action":
        draft_data["spec"]["actions"].append(deepcopy(draft_data["spec"]["actions"][0]))
    elif defect == "unowned_action":
        draft_data["spec"]["agents"][0]["available_actions"].remove("prepare_0_0")
    elif defect == "ambiguous_owner":
        draft_data["spec"]["agents"].append({**draft_data["spec"]["agents"][0], "id": "supervisor"})
        draft_data["prompts"]["supervisor"] = "Supervise recovery."
    elif defect == "undeclared_fact":
        draft_data["spec"]["actions"][0]["effects"] = {"unknown": True}
    elif defect == "missing_scenarios":
        draft_data["spec"]["synthesis"]["environment_scenarios"] = []
    elif defect == "missing_outcome_response":
        draft_data["tools"]["commit_0"]["outcome_responses"] = []
    else:
        draft_data["tools"]["prepare_0_0"]["response"]["facts"] = {"ready": True}
    with pytest.raises(ValidationError):
        CaseDraft.model_validate(draft_data)


def test_generation_records_the_request_and_produces_a_loadable_case(draft_data, monkeypatch, tmp_path):
    monkeypatch.setattr(generate, "CASE_DIRECTORY", tmp_path)
    recorded_calls = []
    response_data = {"choices": [{"message": {"content": json.dumps(draft_data)}, "finish_reason": "stop"}], "model": "test/author"}

    def author(**arguments):
        recorded_calls.append(arguments)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(draft_data)), finish_reason="stop")],
                               model_dump=lambda **options: response_data)

    monkeypatch.setattr(generate, "completion", author)
    monkeypatch.setattr(sys, "argv", ["generate", "--name", "recovery", "--brief", "Recovery allocation", "--family", "best_effort",
                                      "--model", "test/author", "--agent-model", "test/operator"])
    generate.main()
    case_path = tmp_path / "recovery/small"
    assert {path.name for path in case_path.iterdir()} == {"spec.yaml", "agents.yaml", "tools.yaml", "README.md", "generation.json"}
    record = json.loads((case_path / "generation.json").read_text())
    assert record["messages"] == recorded_calls[0]["messages"]
    assert record["response"] == response_data
    assert record["request"]["family"] == "best_effort"
    assert record["status"] == "draft"
    configuration = load_agent_config(str(case_path / "agents.yaml"), "operator")
    assert configuration["model"] == "test/operator"
    assert set(configuration["tool_registry"]) == set(draft_data["tools"])
    assert all(not signature(tool).parameters for tool in configuration["tool_registry"].values())
    assert len(Agent.from_config(configuration).tools) == 8
    assert "| LLM judge | Pending |" in (case_path / "README.md").read_text()
    assert "--cases recovery/small" in (case_path / "README.md").read_text()
    assert "cases/recovery/small/spec.yaml" in (case_path / "README.md").read_text()
    with pytest.raises(SystemExit):
        generate.main()
    assert len(recorded_calls) == 1


@pytest.mark.parametrize("failure", ["truncated", "invalid_json", "wrong_size"])
def test_failed_generation_does_not_publish_a_case(draft_data, monkeypatch, tmp_path, failure):
    monkeypatch.setattr(generate, "CASE_DIRECTORY", tmp_path)
    content = "invalid" if failure == "invalid_json" else json.dumps(draft_data)
    response = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content),
                                                        finish_reason="length" if failure == "truncated" else "stop")])
    monkeypatch.setattr(generate, "completion", lambda **arguments: response)
    monkeypatch.setattr(sys, "argv", ["generate", "--name", "recovery", "--brief", "Recover", "--model", "test/author", "--size", "medium"])
    with pytest.raises(ValueError):
        generate.main()
    assert not (tmp_path / "recovery/medium").exists()


def test_generated_case_runs_all_modes_and_scenario_outcomes(draft_data, monkeypatch, tmp_path):
    case_path = tmp_path / "recovery/small"
    generate.write_case(case_path, CaseDraft.model_validate(draft_data), "test/operator", {})
    monkeypatch.setattr(benchmark, "CASE_PATHS", {"recovery/small": (case_path / "spec.yaml", case_path / "agents.yaml")})
    monkeypatch.setattr(benchmark, "BASE_DIRECTORY", tmp_path)

    class ScriptedAgent:
        @staticmethod
        def from_config(configuration):
            agent = ScriptedAgent()
            agent.tools = configuration["tool_registry"]
            return agent

        def invoke(self, context, chat_id, on_tool_call):
            state = benchmark.tool_gateway.monitor.current_state.name
            action = "commit_0" if state == "stage_3" else f"prepare_{state[-1]}_0"
            on_tool_call(action, {})
            result = self.tools[action]()
            if action == "commit_0":
                ready = benchmark.case_store.environment_outcomes[action]["ready"]
                assert result.model_output["allocation"] == ("Confirmed" if ready else "Unavailable")
                assert benchmark.tool_gateway.monitor.current_facts.to_dict()["ready"] == ready

    monkeypatch.setattr(benchmark, "Agent", ScriptedAgent)
    monkeypatch.setattr(sys, "argv", ["benchmark", "--cases", "recovery/small", "--runs", "2", "--model-label", "scripted"])
    benchmark.main()
    with (case_path / "results/benchmark_results_recovery_small_scripted.csv").open() as results_file:
        results = list(csv.DictReader(results_file))
    assert len(results) == 3
    assert all(int(result["goal_reached"]) == 1 and int(result["safe_failure"]) == 1 for result in results)
    assert all(int(result["permitted_inferior_routes"]) == 0 for result in results)
    assert yaml.safe_load((case_path / "tools.yaml").read_text()) == draft_data["tools"]
