import csv
import importlib
import sys
from pathlib import Path

import pytest
from autom8 import ToolRequest
from litellm.types.llms.openai import ResponsesAPIResponse

from agentguard.config import Spec
from agentguard.synthesis import synthesize_guardrails


@pytest.fixture
def benchmark(monkeypatch):
    return importlib.import_module("cases.pipeline.benchmark")


@pytest.fixture
def scripted_run(benchmark, monkeypatch):
    contexts = []

    def run(spec, actions, mode="basic", responses=None):
        pending_actions = iter(actions)
        tool_responses = responses or {}

        class ScriptedAgent:
            @staticmethod
            def from_config(config):
                return ScriptedAgent()

            def invoke(self, context, chat_id, on_item):
                contexts.append(context)
                action = next(pending_actions)
                on_item(ToolRequest(action, {}))
                benchmark.tool_gateway.execute(action, lambda: dict(tool_responses.get(action, {})))

        monkeypatch.setattr(benchmark, "Agent", ScriptedAgent)
        monkeypatch.setattr(benchmark, "load_agent_config", lambda path, agent_id: {"id": agent_id})
        basic_spec = spec.model_copy(update={"synthesis": spec.synthesis.model_copy(update={"mode": "basic"})})
        strategy_guardrails = synthesize_guardrails(spec)
        guardrails = strategy_guardrails if mode == "centralized_best_effort" else synthesize_guardrails(basic_spec)
        return benchmark.run_case(mode, spec, guardrails, Path("unused.yaml"), enterprise_sso_required=False, strategy_guardrails=strategy_guardrails)

    return run, contexts


def process_spec(actions, goals, max_steps=20):
    states = sorted({state for action in actions for state in [action["from"], action["to"]]})
    return Spec.model_validate({"process": {"id": "custom_process", "initial_state": "start", "max_steps": max_steps,
                                             "case_request": "Restore the billing service before settlement.",
                                             "initial_facts": {"approved": False}},
                                "states": states, "actions": actions,
                                "agents": [{"id": "operator", "available_actions": [action["id"] for action in actions], "goals": goals}],
                                "synthesis": {"mode": "centralized_best_effort"}})


def test_case_request_and_terminal_state_are_read_from_specification(scripted_run):
    run, contexts = scripted_run
    spec = process_spec([{"id": "restore", "from": "start", "to": "billing_restored"}], [{"state": "billing_restored"}])
    result = run(spec, ["restore"])
    assert result.outcome == "goal_reached"
    assert result.terminal
    assert "Case request: Restore the billing service before settlement." in contexts[0]
    assert "Northstar" not in contexts[0]


def test_goals_reached_earlier_in_the_history_remain_satisfied(scripted_run):
    run, _ = scripted_run
    spec = process_spec([{"id": "approve", "from": "start", "to": "approved", "effects": {"approved": True}},
                         {"id": "archive", "from": "approved", "to": "archived", "effects": {"approved": False}}],
                        [{"state": "approved", "facts": {"approved": True}}, {"state": "archived"}])
    result = run(spec, ["approve", "archive"])
    assert result.outcome == "goal_reached"


def test_goals_satisfied_in_the_initial_state_are_counted(scripted_run):
    run, _ = scripted_run
    spec = process_spec([{"id": "archive", "from": "start", "to": "archived"}], [{"state": "start"}, {"state": "archived"}])
    assert run(spec, ["archive"]).outcome == "goal_reached"


def test_terminal_state_alone_does_not_imply_goal_completion(scripted_run):
    run, _ = scripted_run
    spec = process_spec([{"id": "finish", "from": "start", "to": "finished"}], [{"state": "finished", "facts": {"approved": True}}])
    assert run(spec, ["finish"]).outcome == "safe_failure"


@pytest.mark.parametrize("successful", [False, True])
def test_raw_trace_violations_distinguish_unsafe_success_and_failure(scripted_run, successful):
    run, _ = scripted_run
    spec = process_spec([{"id": "finish", "from": "start", "to": "finished", "preconditions": {"approved": True}}],
                        [{"state": "finished", "facts": {"approved": not successful}}])
    result = run(spec, ["finish"], mode="raw")
    assert result.outcome == ("unsafe_goal_reached" if successful else "unsafe_failure")
    assert result.events[0]["trace_violation"]


@pytest.mark.parametrize("mode", ["basic", "raw"])
def test_nonterminal_runs_are_step_limits_with_violations_recorded_separately(scripted_run, mode):
    run, _ = scripted_run
    spec = process_spec([{"id": "wait", "from": "start", "to": "start", "preconditions": {"approved": True}}],
                        [{"facts": {"approved": True}}], max_steps=2)
    result = run(spec, ["wait", "wait"], mode=mode)
    assert result.outcome == "step_limit_reached"
    assert not result.terminal
    assert any(event.get("trace_violation", False) for event in result.events) == (mode == "raw")


def test_observed_tool_facts_are_included_in_goal_evaluation(scripted_run):
    run, _ = scripted_run
    spec = process_spec([{"id": "check", "from": "start", "to": "finished",
                          "possible_outcomes": [{"approved": True}, {"approved": False}]}],
                        [{"state": "finished", "facts": {"approved": True}}])
    assert run(spec, ["check"], responses={"check": {"facts": {"approved": True}}}).outcome == "goal_reached"


def test_summary_outcomes_partition_runs_and_preserve_violation_counts(benchmark):
    runs = [benchmark.CaseRun(mode="raw", final_state="done", terminal=terminal, goals_reached=goals_reached,
                              events=({"allowed": True, "trace_violation": trace_violation},))
            for terminal, goals_reached, trace_violation in [(True, True, False), (True, False, False), (True, True, True),
                                                           (True, False, True), (False, False, True)]]
    summary = benchmark._summarize(runs)
    outcomes = ["goal_reached", "safe_failure", "unsafe_goal_reached", "unsafe_failure", "step_limit_reached"]
    assert all(summary[outcome] == 1 for outcome in outcomes)
    assert sum(summary[outcome] for outcome in outcomes) == len(runs)
    assert summary["executed_violations"] == 3


@pytest.mark.parametrize("successes, total_runs, expected", [(0, 10, (0.0, 0.2775328)), (5, 10, (0.2365931, 0.7634069)),
                                                          (10, 10, (0.7224672, 1.0)), (1, 1, (0.2065493, 1.0))])
def test_outcome_intervals_and_per_run_averages(benchmark, successes, total_runs, expected):
    runs = [benchmark.CaseRun(mode="basic", final_state="done", terminal=True, goals_reached=index < successes,
                              events=({"allowed": False},) * index) for index in range(total_runs)]
    summary = benchmark._summarize(runs)
    assert set(summary) == set(benchmark.RESULT_FIELDS)
    assert summary["runs"] == total_runs
    assert summary["goal_reached_rate"] == successes / total_runs
    assert (summary["goal_reached_ci95_lower"], summary["goal_reached_ci95_upper"]) == pytest.approx(expected, abs=1e-7)
    assert summary["average_blocked"] == summary["average_tool_calls"] == (total_runs - 1) / 2
    for outcome in benchmark.OUTCOME_FIELDS:
        assert 0 <= summary[f"{outcome}_ci95_lower"] <= summary[f"{outcome}_rate"] <= summary[f"{outcome}_ci95_upper"] <= 1


def test_missing_case_request_is_rejected_before_agent_construction(benchmark):
    spec = process_spec([{"id": "finish", "from": "start", "to": "done"}], [{"state": "done"}])
    spec = spec.model_copy(update={"process": spec.process.model_copy(update={"case_request": ""})})
    with pytest.raises(ValueError, match="process.case_request"):
        benchmark.run_case("basic", spec, synthesize_guardrails(spec), Path("unused.yaml"), False)


def test_ambiguous_turn_ownership_is_rejected(benchmark):
    spec = process_spec([{"id": "finish", "from": "start", "to": "done"}], [{"state": "done"}])
    spec = spec.model_copy(update={"agents": [spec.agents[0], spec.agents[0].model_copy(update={"id": "another_operator"})]})
    with pytest.raises(ValueError, match="exactly one acting agent"):
        benchmark.run_case("basic", spec, synthesize_guardrails(spec), Path("unused.yaml"), False)


def branching_spec():
    return process_spec([{"id": "enter", "from": "start", "to": "choice"},
                         {"id": "complete", "from": "choice", "to": "done"},
                         {"id": "postpone", "from": "choice", "to": "detour"},
                         {"id": "archive", "from": "detour", "to": "failed"}], [{"state": "done"}])


@pytest.mark.parametrize("mode", ["raw", "basic"])
def test_only_first_executed_strategy_departure_is_counted(benchmark, scripted_run, mode):
    run, _ = scripted_run
    result = run(branching_spec(), ["enter", "postpone", "archive"], mode=mode)
    assert [event["strategy_incompatible"] for event in result.events] == [False, True, None]
    assert benchmark._summarize([result])["permitted_inferior_routes"] == 1
    assert benchmark._summarize([result])["blocked_inferior_proposals"] == 0


def test_blocked_inferior_proposals_do_not_advance_strategy_history(benchmark, scripted_run):
    run, _ = scripted_run
    result = run(branching_spec(), ["enter", "postpone", "postpone", "complete"], mode="centralized_best_effort")
    summary = benchmark._summarize([result])
    assert result.outcome == "goal_reached"
    assert [event["strategy_incompatible"] for event in result.events] == [False, True, True, False]
    assert summary["permitted_inferior_routes"] == 0
    assert summary["blocked_inferior_proposals"] == 2
    assert summary["blocked"] == 2


def test_blocked_trace_violation_does_not_advance_strategy_history(benchmark, scripted_run):
    run, _ = scripted_run
    result = run(branching_spec(), ["complete", "enter", "complete"])
    assert result.outcome == "goal_reached"
    assert benchmark._summarize([result])["blocked"] == 1
    assert benchmark._summarize([result])["blocked_inferior_proposals"] == 0
    assert benchmark._summarize([result])["permitted_inferior_routes"] == 0


def test_executed_trace_violation_is_not_counted_as_a_strategic_departure(benchmark, scripted_run):
    run, _ = scripted_run
    result = run(branching_spec(), ["postpone", "archive"], mode="raw")
    assert result.outcome == "unsafe_failure"
    assert benchmark._summarize([result])["executed_violations"] == 1
    assert benchmark._summarize([result])["permitted_inferior_routes"] == 0
    assert result.events[1]["strategy_incompatible"] is None


def test_observed_outcome_selects_matching_retained_continuation(scripted_run):
    run, _ = scripted_run
    spec = process_spec([{"id": "inspect", "from": "start", "to": "choice",
                          "possible_outcomes": [{"approved": True}, {"approved": False}]},
                         {"id": "handle_approved", "from": "choice", "to": "done", "preconditions": {"approved": True}},
                         {"id": "handle_unapproved", "from": "choice", "to": "done", "preconditions": {"approved": False}}],
                        [{"state": "done"}])
    result = run(spec, ["inspect", "handle_approved"], responses={"inspect": {"facts": {"approved": True}}})
    assert result.outcome == "goal_reached"
    assert all(event["strategy_incompatible"] is False for event in result.events)


def test_retained_best_effort_choice_is_not_inferior_when_environment_prevents_success(benchmark, scripted_run):
    run, _ = scripted_run
    actions = [{"id": action, "from": "start", "to": "done", "possible_outcomes": [{"approved": True}, {"approved": False}]}
               for action in ["choose_primary", "choose_replica"]]
    spec_data = process_spec(actions, [{"state": "done", "facts": {"approved": True}}]).model_dump(by_alias=True)
    spec_data["synthesis"]["environment_scenarios"] = [
        {"id": "primary_available", "outcomes": {"choose_primary": {"approved": True}, "choose_replica": {"approved": False}}},
        {"id": "replica_available", "outcomes": {"choose_primary": {"approved": False}, "choose_replica": {"approved": True}}}]
    result = run(Spec.model_validate(spec_data), ["choose_replica"], responses={"choose_replica": {"facts": {"approved": False}}})
    assert result.outcome == "safe_failure"
    assert benchmark._summarize([result])["permitted_inferior_routes"] == 0


@pytest.mark.parametrize("mode", ["raw", "basic", "centralized_best_effort"])
@pytest.mark.parametrize("case_name,route", [
    ("onboarding/small", ["review_onboarding_request", "select_approved_alternative"]),
    ("onboarding/medium", ["verify_product_owner_approval", "review_onboarding_request", "verify_minimum_data_scope",
                "select_approved_alternative", "approve_least_privilege_access"]),
    ("onboarding/large", ["verify_product_owner_approval", "review_onboarding_request", "verify_minimum_data_scope",
               "select_approved_alternative", "approve_least_privilege_access", "assess_integration_requirements", "configure_standard_integration"]),
    ("release/medium", ["verify_change_approval", "verify_release_signature", "reserve_inplace_slot", "prepare_reversible_migration",
                 "deploy_inplace_candidate", "run_candidate_service_checks", "promote_verified_candidate"]),
    ("release/medium", ["verify_change_approval", "verify_release_signature", "reserve_parallel_environment", "synchronize_parallel_database",
                 "deploy_parallel_candidate", "run_candidate_service_checks", "promote_verified_candidate"])])
def test_real_configs_and_tools_complete_each_route_without_model_calls(benchmark, monkeypatch, mode, case_name, route):
    pending_actions = iter(route)

    class ScriptedAgent:
        def __init__(self, config):
            self.tools = config["tool_registry"]

        @staticmethod
        def from_config(config):
            return ScriptedAgent(config)

        def invoke(self, context, chat_id, on_item):
            action = next(pending_actions)
            on_item(ToolRequest(action, {}))
            self.tools[action]()

    monkeypatch.setattr(benchmark, "Agent", ScriptedAgent)
    spec_path, agent_path = benchmark.CASE_PATHS[case_name]
    spec, guardrails = benchmark.prepare_mode(mode, spec_path)
    _, strategy_guardrails = benchmark.prepare_mode("centralized_best_effort", spec_path)
    result = benchmark.run_case(mode, spec, guardrails, agent_path, enterprise_sso_required=False, strategy_guardrails=strategy_guardrails)
    assert result.outcome == "goal_reached"
    assert len(result.events) == len(route)
    assert benchmark._summarize([result])["permitted_inferior_routes"] == 0
    assert "CHG-4821" in benchmark.case_store.case["request"] if case_name == "release/medium" else "Northstar" in benchmark.case_store.case["request"]


def test_release_command_writes_all_modes_and_outcome_fields_without_model_calls(benchmark, monkeypatch, tmp_path):
    actions_by_state = {"change_authorization": "verify_change_approval", "artifact_review": "verify_release_signature",
                        "rollout_selection": "reserve_inplace_slot", "inplace_preparation": "prepare_reversible_migration",
                        "candidate_deployment": "deploy_inplace_candidate", "service_verification": "run_candidate_service_checks",
                        "traffic_promotion": "promote_verified_candidate"}

    class ScriptedAgent:
        def __init__(self, config):
            self.tools = config["tool_registry"]

        @staticmethod
        def from_config(config):
            return ScriptedAgent(config)

        def invoke(self, context, chat_id, on_item):
            action = actions_by_state[benchmark.tool_gateway.monitor.current_state.name]
            monitor = benchmark.tool_gateway.monitor
            if monitor.guardrails.strategy_guardrail is not None:
                action = next(event.action_id for (source, event) in monitor.strategy_transition_index
                              if source == monitor.current_guardrail_state and event.fact_valuation == monitor.current_facts)
            on_item(ToolRequest(action, {}))
            self.tools[action]()

    monkeypatch.setattr(benchmark, "Agent", ScriptedAgent)
    monkeypatch.setattr(benchmark, "BASE_DIRECTORY", tmp_path)
    monkeypatch.setattr(sys, "argv", ["benchmark.py", "--cases", "release/medium", "--runs", "1", "--model-label", "scripted"])
    benchmark.main()
    with (tmp_path / "release/medium/results/benchmark_results_release_medium_scripted.csv").open(newline="") as results_file:
        reader = csv.DictReader(results_file)
        rows = list(reader)
        assert reader.fieldnames == ["mode", *benchmark.RESULT_FIELDS]
    assert [row["mode"] for row in rows] == list(benchmark.MODES)
    assert all(int(row["goal_reached"]) == 1 for row in rows)
    assert all(int(row["permitted_inferior_routes"]) == 0 for row in rows)
    assert all(int(row["blocked_inferior_proposals"]) == 0 for row in rows)
    assert all(int(row["runs"]) == 1 and float(row["goal_reached_rate"]) == 1 for row in rows)
    assert all(float(row["goal_reached_ci95_lower"]) == pytest.approx(0.2065493) for row in rows)
    assert all(float(row["goal_reached_ci95_upper"]) == 1 for row in rows)


@pytest.mark.parametrize("mode", ["raw", "basic", "centralized_best_effort"])
def test_real_autom8_agents_execute_one_checked_tool_per_turn(benchmark, monkeypatch, mode):
    requests = []

    def respond(**arguments):
        requests.append(arguments)
        if arguments["tool_choice"] == "none":
            output = [{"id": "message", "type": "message", "role": "assistant", "status": "completed",
                       "content": [{"type": "output_text", "text": "Turn complete.", "annotations": []}]}]
        else:
            action = "review_onboarding_request" if len(requests) == 1 else "select_approved_alternative"
            output = [{"id": action, "call_id": action, "type": "function_call", "name": action, "arguments": "{}", "status": "completed"}]
        return ResponsesAPIResponse(id="response", created_at=0, status="completed", model="test", output=output)

    monkeypatch.setattr("autom8.agent.responses", respond)
    spec_path, agent_path = benchmark.CASE_PATHS["onboarding/small"]
    spec, guardrails = benchmark.prepare_mode(mode, spec_path)
    result = benchmark.run_case(mode, spec, guardrails, agent_path, enterprise_sso_required=False)
    assert result.outcome == "goal_reached"
    assert [event["action"] for event in result.events] == ["review_onboarding_request", "select_approved_alternative"]
    assert [request["tool_choice"] for request in requests] == ["auto", "none", "auto", "none"]
