import json
import sys
from pathlib import Path

import pytest
import yaml

from agentguard.config import Spec
from cases.pipeline import validate


def make_spec(actions, *, facts=None, goals=None, scenarios=None, max_steps=5):
    states = sorted({"start", *(state for action in actions for state in [action["from"], action["to"]])})
    return Spec.model_validate({"process": {"id": "test", "initial_state": "start", "case_request": "Complete the operation.",
                                             "initial_facts": facts or {"ready": False, "viable": True}, "max_steps": max_steps},
                                "states": states, "actions": actions,
                                "agents": [{"id": "operator", "available_actions": [action["id"] for action in actions],
                                            "goals": goals or [{"state": "done", "facts": {"ready": True}}]}],
                                "synthesis": {"mode": "centralized_best_effort", "environment_scenarios": scenarios or []}})


@pytest.fixture
def winning_spec():
    choices = [{"id": action, "from": "start", "to": "prepared", "effects": {"viable": action != "spoil"}}
               for action in ["prepare_a", "prepare_b", "spoil"]]
    continuation = [{"id": action, "from": source, "to": target, "preconditions": {"viable": True}}
                    for action, source, target in [("inspect", "prepared", "checked"), ("approve", "checked", "approved"),
                                                   ("finish", "approved", "done")]]
    continuation[-1]["effects"] = {"ready": True}
    return make_spec(choices + continuation)


@pytest.fixture
def best_effort_spec():
    actions = [{"id": action, "from": "start", "to": "done", "possible_outcomes": [{"ready": True}, {"ready": False}]}
               for action in ["primary", "replica", "shared"]]
    scenarios = [{"id": f"scenario_{index}", "outcomes": {action["id"]: {"ready": action["id"] in successes} for action in actions}}
                 for index, successes in enumerate([["primary"], ["replica"], ["primary", "shared"]])]
    return make_spec(actions, scenarios=scenarios)


def test_deadlocks_are_retained_and_early_legal_departures_are_counted(winning_spec):
    report = validate.validate_case(winning_spec, family="winning", blocked_slack=1)
    assert report["status"] == "passed", report["errors"]
    assert report["winning_strategies"] == 2
    assert report["distinct_strategies"] == 3
    assert report["dominated_strategies"] == 1
    assert report["deadlocks"] == [{"state": "prepared", "facts": {"ready": False, "viable": False}}]
    assert report["unsuccessful_terminals"] == []
    assert report["longest_path"] == 4 and report["blocked_slack"] == 1
    assert report["excluded_legal_actions"] == ["spoil"]
    assert report["early_excluded_choices"] == report["excluded_legal_choices"] == 1
    assert report["interventions"][0]["remaining_retained_decisions"] == 3


def test_unsuccessful_terminal_is_distinct_from_a_deadlock(winning_spec):
    data = winning_spec.model_dump(by_alias=True)
    data["states"].append("deferred")
    data["actions"].append({"id": "defer", "from": "checked", "to": "deferred"})
    data["agents"][0]["available_actions"].append("defer")
    report = validate.validate_case(Spec.model_validate(data))
    assert report["status"] == "passed", report["errors"]
    assert len(report["deadlocks"]) == len(report["unsuccessful_terminals"]) == 1
    assert report["unsuccessful_terminals"][0]["state"] == "deferred"


def test_unreachable_trace_invalid_options_are_reported_without_rejection(winning_spec):
    data = winning_spec.model_dump(by_alias=True)
    data["states"].append("unused")
    data["actions"].append({"id": "unused_action", "from": "unused", "to": "done"})
    data["agents"][0]["available_actions"].append("unused_action")
    report = validate.validate_case(Spec.model_validate(data))
    assert report["status"] == "passed", report["errors"]
    assert report["unreachable_states"] == ["unused"]
    assert report["unreachable_actions"] == ["unused_action"]


def test_cycles_are_rejected_even_when_the_cycle_is_unreachable(winning_spec):
    data = winning_spec.model_dump(by_alias=True)
    data["states"].append("unused")
    data["actions"].append({"id": "loop", "from": "unused", "to": "unused"})
    data["agents"][0]["available_actions"].append("loop")
    report = validate.validate_case(Spec.model_validate(data))
    assert report["status"] == "failed" and report["acyclic"] is False
    assert "cycle" in report["errors"][0]


def test_budget_checks_the_full_executable_path_not_only_the_horizon(winning_spec):
    short_spec = winning_spec.model_copy(update={"process": winning_spec.process.model_copy(update={"max_steps": 2})})
    report = validate.validate_case(short_spec)
    assert report["longest_path"] == 4
    assert report["status"] == "failed"
    assert any("max_steps must be at least 4" in error for error in report["errors"])
    report = validate.validate_case(winning_spec, blocked_slack=2)
    assert any("max_steps must be at least 6" in error for error in report["errors"])


def test_best_effort_requires_dominance_and_distinct_incomparable_success_patterns(best_effort_spec):
    report = validate.validate_case(best_effort_spec, family="best_effort")
    assert report["status"] == "passed", report["errors"]
    assert report["winning_strategies"] == 0
    assert report["retained_strategies"] == report["retained_success_patterns"] == 2
    assert report["dominated_strategies"] == 1
    assert report["excluded_legal_actions"] == ["shared"]
    assert report["early_excluded_choices"] == 0
    data = best_effort_spec.model_dump(by_alias=True)
    for scenario in data["synthesis"]["environment_scenarios"]:
        scenario["outcomes"]["shared"] = dict(scenario["outcomes"]["primary"])
    report = validate.validate_case(Spec.model_validate(data))
    assert any("strictly dominated" in error for error in report["errors"])
    for scenario in data["synthesis"]["environment_scenarios"]:
        scenario["outcomes"]["replica"] = dict(scenario["outcomes"]["primary"])
    report = validate.validate_case(Spec.model_validate(data))
    assert any("incomparable" in error for error in report["errors"])


@pytest.mark.parametrize("copy_id", ["renamed_copy", "scenario_0"])
def test_identical_scenarios_and_unrealized_outcomes_are_rejected(best_effort_spec, copy_id):
    data = best_effort_spec.model_dump(by_alias=True)
    scenarios = data["synthesis"]["environment_scenarios"]
    scenarios.append({**scenarios[0], "id": copy_id})
    report = validate.validate_case(Spec.model_validate(data))
    assert report["status"] == "failed"
    assert report["errors"] == [f"Environment scenarios 'scenario_0' and {copy_id!r} have identical outcomes; "
                                "each must represent a different situation."]
    data["synthesis"]["environment_scenarios"] = scenarios[:2]
    report = validate.validate_case(Spec.model_validate(data))
    assert report["status"] == "failed"
    assert any("Outcome {\"ready\": true} of action 'shared' occurs in no environment scenario" in error for error in report["errors"])


def test_route_specific_goals_are_reported_as_a_goal_conflict(winning_spec):
    data = winning_spec.model_dump(by_alias=True)
    data["process"]["initial_facts"].update({"route_a": False, "route_b": False})
    for action, route in zip(data["actions"], ["route_a", "route_b"]):
        action["effects"][route] = True
    data["agents"][0]["goals"] = [{"facts": {"route_a": True}}, {"facts": {"route_b": True}}]
    report = validate.validate_case(Spec.model_validate(data), family="winning")
    assert report["status"] == "failed" and report["goal_diagnostics"] == []
    assert "Each goal is reachable separately" in report["errors"][0] and "operator requires" in report["errors"][0]
    assert "succeeds in 0 of 1 environment scenarios" in report["errors"][1]


def test_reachability_respects_correlated_environment_scenarios():
    actions = [{"id": f"observe_{name}", "from": source, "to": target, "possible_outcomes": [{name: True}, {name: False}]}
               for name, source, target in [("a", "start", "middle"), ("b", "middle", "checked")]]
    actions += [{"id": "impossible", "from": "checked", "to": "done", "preconditions": {"a": True, "b": False}},
                *[{"id": f"finish_{index}", "from": "start", "to": "done", "effects": {"ready": True}} for index in range(2)]]
    scenarios = [{"id": str(value), "outcomes": {"observe_a": {"a": value}, "observe_b": {"b": value}}} for value in [False, True]]
    report = validate.validate_case(make_spec(actions, facts={"a": False, "b": False, "ready": False}, scenarios=scenarios))
    assert report["status"] == "passed", report["errors"]
    assert report["unreachable_actions"] == ["impossible"]
    assert len(report["deadlocks"]) == 2
    assert all(situation["facts"]["a"] == situation["facts"]["b"] for situation in report["deadlocks"])


def test_goals_reached_earlier_are_preserved_after_facts_are_erased():
    actions = [{"id": action, "from": "start", "to": "approved", "effects": {"ready": action != "skip"}}
               for action in ["approve_a", "approve_b", "skip"]]
    actions += [{"id": "archive", "from": "approved", "to": "done", "effects": {"ready": False}}]
    spec = make_spec(actions, goals=[{"state": "approved", "facts": {"ready": True}}, {"state": "done"}])
    report = validate.validate_case(spec)
    assert report["status"] == "passed", report["errors"]
    assert report["winning_strategies"] == 2
    assert len(report["unsuccessful_terminals"]) == 1


@pytest.mark.parametrize("limit", ["evaluations", "time", "nodes"])
def test_analysis_limits_are_inconclusive_not_passed(winning_spec, monkeypatch, limit):
    options = {}
    if limit == "evaluations":
        options["max_evaluations"] = 1
    elif limit == "nodes":
        monkeypatch.setattr(validate, "MAX_SITUATIONS", 1)
    else:
        ticks = iter([0, 100])
        monkeypatch.setattr(validate, "monotonic", lambda: next(ticks))
    report = validate.validate_case(winning_spec, **options)
    assert report["status"] == "inconclusive"
    assert report["errors"]
    assert "winning_strategies" not in report


def write_case_files(folder, spec):
    folder.mkdir(parents=True)
    (folder / "spec.yaml").write_text(yaml.safe_dump(spec.model_dump(by_alias=True)))
    (folder / "agents.yaml").write_text(yaml.safe_dump({"defaults": {"model": "test/operator", "max_completion_tokens": 1000, "tool_choice": "auto"},
                                                        "agents": [{"id": "operator", "system_prompt": "Complete the task.",
                                                                    "tool_names": spec.agents[0].available_actions}]}))
    (folder / "tools.yaml").write_text(yaml.safe_dump({action.id: {"description": "Perform the operation.", "response": {},
                                                                "outcome_responses": [{} for _ in action.possible_outcomes]} for action in spec.actions}))
    (folder / "README.md").write_text("# Case\n\nKeep this explanation.\n")


@pytest.mark.parametrize("max_evaluations,status,exit_code", [(100000, "passed", 0), (1, "inconclusive", 2)])
def test_standalone_command_saves_reports_and_updates_readme_idempotently(winning_spec, monkeypatch, tmp_path, max_evaluations, status, exit_code):
    folder = tmp_path / "task/small"
    write_case_files(folder, winning_spec)
    monkeypatch.setattr(sys, "argv", ["validate.py", str(folder), "--winning-strategies", "2", "--max-evaluations", str(max_evaluations)])
    for _ in range(2):
        with pytest.raises(SystemExit) as result:
            validate.main()
        assert result.value.code == exit_code
    report = json.loads((folder / "validation.json").read_text())
    assert report["status"] == status
    if status == "passed":
        assert report["winning_strategies"] == 2
    assert report["tool_responses"] == "declarative responses checked"
    readme = (folder / "README.md").read_text()
    assert "Keep this explanation." in readme
    assert readme.count(validate.REPORT_START) == 1
    assert "| Deadlocks / unsuccessful terminals | 1 / 0 |" in readme
    assert "| LLM judge | Pending |" in readme


def test_binding_failures_are_reported_and_do_not_leave_old_passes(winning_spec, monkeypatch, tmp_path):
    folder = tmp_path / "task/small"
    write_case_files(folder, winning_spec)
    (folder / "tools.yaml").write_text("{}")
    monkeypatch.setattr(sys, "argv", ["validate.py", str(folder)])
    with pytest.raises(SystemExit) as result:
        validate.main()
    assert result.value.code == 1
    report = json.loads((folder / "validation.json").read_text())
    assert report["status"] == "failed"
    assert "one tool for each action" in report["errors"][0]
    assert "| Deadlocks / unsuccessful terminals | — / — |" in (folder / "README.md").read_text()


def test_python_cases_expose_the_response_coverage_limitation():
    folder = Path(__file__).resolve().parents[1] / "cases/onboarding/medium"
    spec, response_check = validate.load_case(folder)
    assert spec.process.id == "urgent_vendor_onboarding_medium"
    assert response_check == "Python response coverage requires execution tests"


def test_synthesis_decision_collection_is_also_bounded(monkeypatch):
    monkeypatch.setattr(validate, "MAX_SITUATIONS", 10)
    actions = [{"id": f"observe_{index}", "from": "start" if index == 0 else f"stage_{index}", "to": f"stage_{index + 1}",
                "possible_outcomes": [{f"fact_{index}": True}, {f"fact_{index}": False}]} for index in range(4)]
    facts = {f"fact_{index}": False for index in range(4)}
    facts["ready"] = False
    scenarios = [{"id": "all_true", "outcomes": {action["id"]: {f"fact_{index}": True} for index, action in enumerate(actions)}}]
    spec = make_spec(actions, facts=facts, goals=[{"facts": {"ready": True}}], scenarios=scenarios)
    report = validate.validate_case(spec)
    assert report["reachable_state_facts"] == 5
    assert report["status"] == "inconclusive"
    assert "Decision graph" in report["errors"][-1]


def test_validator_reuses_generation_slack_requirements(winning_spec, monkeypatch, tmp_path):
    folder = tmp_path / "task/small"
    write_case_files(folder, winning_spec)
    (folder / "generation.json").write_text(json.dumps({"request": {"winning_strategies": 2, "blocked_slack": 2}}))
    monkeypatch.setattr(sys, "argv", ["validate.py", str(folder)])
    with pytest.raises(SystemExit) as result:
        validate.main()
    assert result.value.code == 1
    report = json.loads((folder / "validation.json").read_text())
    assert report["requirements"]["blocked_slack"] == 2
    assert any("max_steps must be at least 6" in error for error in report["errors"])


def test_agent_tool_lists_are_checked_against_the_specification(winning_spec, tmp_path):
    folder = tmp_path / "task/small"
    write_case_files(folder, winning_spec)
    agent_path = folder / "agents.yaml"
    data = yaml.safe_load(agent_path.read_text())
    data["agents"][0]["tool_names"].pop()
    agent_path.write_text(yaml.safe_dump(data))
    with pytest.raises(ValueError, match="Configured tool names"):
        validate.load_case(folder)


def test_failed_winning_cases_receive_goal_and_trace_diagnostics_without_best_effort_noise(winning_spec):
    data = winning_spec.model_dump(by_alias=True)
    data["agents"][0]["goals"] = [{"state": "prepared", "facts": {"ready": True}}]
    report = validate.validate_case(Spec.model_validate(data), family="winning", winning_strategies=3)
    assert report["status"] == "failed" and len(report["errors"]) == 3
    assert "goals are unreachable: operator requires" in report["errors"][0]
    assert not any("incomparable" in error or "dominated" in error for error in report["errors"])
    goal = report["goal_diagnostics"][0]
    assert goal["requirement"] == {"state": "prepared", "facts": {"ready": True}}
    assert goal["closest_situation"]["state"] == "prepared"
    assert goal["closest_situation"]["facts"]["ready"] is False
    assert goal["missing_facts"] == {"ready": True}
    diagnostic = report["strategy_diagnostics"]
    assert diagnostic["maximum_successful_scenarios"] == 0
    assert diagnostic["failure_example"]["steps"][-1]["action"] == "finish"
    assert diagnostic["failure_example"]["final_facts"]["ready"] is True
    assert diagnostic["failure_example"]["unmet_goals"][0]["requirement"] == goal["requirement"]


def test_count_feedback_identifies_winning_routes_choice_points_and_deadlock_causes(winning_spec):
    data = winning_spec.model_dump(by_alias=True)
    for action_id in ["prepare_c", "prepare_d"]:
        data["actions"].append({"id": action_id, "from": "start", "to": "prepared", "effects": {"viable": True}})
        data["agents"][0]["available_actions"].append(action_id)
    report = validate.validate_case(Spec.model_validate(data), family="winning", winning_strategies=3)
    assert report["winning_strategies"] == 4
    diagnostic = report["strategy_diagnostics"]
    assert len(diagnostic["winning_examples"]) == 4
    assert len({example["scenario_actions"][0][0] for example in diagnostic["winning_examples"]}) == 4
    assert len(report["retained_choice_points"][0]["allowed_actions"]) == 4
    failure = diagnostic["failure_example"]
    assert failure["ending"] == "deadlock" and failure["steps"][0]["action"] == "spoil"
    assert failure["disabled_actions"] == [{"action": "inspect", "missing_facts": {"viable": True}}]
