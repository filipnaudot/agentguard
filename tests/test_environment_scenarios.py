import csv
import json
import sys
from collections import Counter

import pytest
from autom8 import ToolRequest

from agentguard import synthesize_guardrails
from agentguard.runtime import TraceMonitor
from cases.pipeline import benchmark
from cases.pipeline.case_config import load_agent_config
from cases.pipeline.render_guardrail_html import render_html


def test_fallback_retains_incomparable_routes_instead_of_the_dominated_route(uncertain_spec):
    strategy = synthesize_guardrails(uncertain_spec).strategy_guardrail
    assert strategy.strategy_kind == "best_effort"
    assert strategy.environment_scenario_count == 4
    assert strategy.retained_strategy_count == 3
    assert {transition.event.action_id for transition in strategy.transitions} == {"route_a", "route_b", "route_c", "complete", "defer"}
    success_sets = {action.id: {scenario.id for scenario in uncertain_spec.synthesis.environment_scenarios
                              if scenario.outcomes[action.id]["available"]} for action in uncertain_spec.actions if action.possible_outcomes}
    assert all(len(success_sets[route]) == 3 for route in ["route_a", "route_b", "route_c"])
    assert all(success_sets["route_d"] < success_sets[route] for route in ["route_a", "route_b", "route_c"])
    retained = {route: successes for route, successes in success_sets.items() if route != "route_d"}
    assert all(not successes <= alternative for route, successes in retained.items() for other, alternative in retained.items() if route != other)
    total_weight = sum(scenario.weight for scenario in uncertain_spec.synthesis.environment_scenarios)
    for route, successes in success_sets.items():
        weight = sum(scenario.weight for scenario in uncertain_spec.synthesis.environment_scenarios if scenario.id in successes)
        assert weight / total_weight == pytest.approx(0.7 if route == "route_d" else 0.9)


def test_fixed_mix_has_exact_counts_and_reproducible_order(uncertain_spec):
    original = uncertain_spec.model_dump()
    schedule = benchmark._environment_schedule(uncertain_spec, 20)
    assert Counter(scenario.id for scenario in schedule) == {"all_available": 14, "route_a_unavailable": 2,
                                                            "route_b_unavailable": 2, "route_c_unavailable": 2}
    assert schedule == benchmark._environment_schedule(uncertain_spec, 20)
    assert uncertain_spec.model_dump() == original


@pytest.mark.parametrize("runs", [1, 7, 10, 23])
def test_mix_rounding_preserves_the_requested_run_count(uncertain_spec, runs):
    schedule = benchmark._environment_schedule(uncertain_spec, runs)
    assert len(schedule) == runs
    total_weight = sum(scenario.weight for scenario in uncertain_spec.synthesis.environment_scenarios)
    counts = Counter(scenario.id for scenario in schedule)
    assert all(abs(counts[scenario.id] - runs * scenario.weight / total_weight) < 1
               for scenario in uncertain_spec.synthesis.environment_scenarios)


def test_schedule_uses_declared_weights_and_supports_no_environments(uncertain_spec):
    scenarios = [scenario.model_copy(update={"weight": weight})
                 for scenario, weight in zip(uncertain_spec.synthesis.environment_scenarios, [2, 1, 1])]
    changed = uncertain_spec.model_copy(update={"synthesis": uncertain_spec.synthesis.model_copy(update={"environment_scenarios": scenarios})})
    assert Counter(scenario.id for scenario in benchmark._environment_schedule(changed, 8)) == {"all_available": 4, "route_a_unavailable": 2,
                                                                                             "route_b_unavailable": 2}
    empty = uncertain_spec.model_copy(update={"synthesis": uncertain_spec.synthesis.model_copy(update={"environment_scenarios": []})})
    assert benchmark._environment_schedule(empty, 3) == [None, None, None]


@pytest.mark.parametrize("mode", ["raw", "basic", "centralized_best_effort"])
@pytest.mark.parametrize("scenario_index", [0, 1, 2, 3])
def test_benchmark_passes_selected_environment_to_declarative_tools(uncertain_spec, uncertain_case, monkeypatch, mode, scenario_index):
    scenario = uncertain_spec.synthesis.environment_scenarios[scenario_index]
    successful = scenario.outcomes["route_a"]["available"]
    pending = iter(["route_a", "complete" if successful else "defer"])

    class ScriptedAgent:
        def __init__(self, config):
            self.tools = config["tool_registry"]

        @staticmethod
        def from_config(config):
            return ScriptedAgent(config)

        def invoke(self, context, chat_id, on_item):
            assert scenario.id not in context
            action = next(pending)
            on_item(ToolRequest(action, {}))
            self.tools[action]()

    monkeypatch.setattr(benchmark, "Agent", ScriptedAgent)
    full = synthesize_guardrails(uncertain_spec)
    spec, guardrails = benchmark.prepare_mode(mode, uncertain_case / "spec.yaml")
    run = benchmark.run_case(mode, spec, guardrails, uncertain_case / "agents.yaml", False,
                             strategy_guardrails=full, environment_scenario=scenario)
    assert run.outcome == ("goal_reached" if successful else "safe_failure")
    assert run.events[0]["facts"] == scenario.outcomes["route_a"]
    assert len(run.events) == 2
    assert all(event["strategy_incompatible"] is False for event in run.events)


def test_dominated_route_is_locally_valid_and_strategy_blocked(uncertain_spec, uncertain_case):
    full = synthesize_guardrails(uncertain_spec)
    _, basic = benchmark.prepare_mode("basic", uncertain_case / "spec.yaml")
    assert TraceMonitor(uncertain_spec, basic).process({"agent": "operator", "action": "route_d"}).allowed
    assert not TraceMonitor(uncertain_spec, full).process({"agent": "operator", "action": "route_d"}).allowed


def test_loader_and_renderer_accept_the_declarative_case(uncertain_spec, uncertain_case):
    for agent in uncertain_spec.agents:
        config = load_agent_config(str(uncertain_case / "agents.yaml"), agent.id)
        assert set(config["tool_registry"]) == set(agent.available_actions)
    assert "stateDiagram-v2" in render_html(uncertain_spec.model_dump(by_alias=True))


def test_command_reuses_the_same_scenario_mix_for_every_applicable_mode(uncertain_spec, uncertain_case, monkeypatch, tmp_path):
    schedules = {mode: [] for mode in benchmark.MODES}

    def run(mode, spec, guardrails, *, agent_config_path, enterprise_sso_required, strategy_guardrails, environment_scenario, model):
        schedules[mode].append(environment_scenario.id)
        successful = environment_scenario.outcomes["route_a"]["available"]
        return benchmark.CaseRun(mode, "done" if successful else "failed", True, successful, ())

    monkeypatch.setattr(benchmark, "CASE_PATHS", {"uncertain/small": (uncertain_case / "spec.yaml", uncertain_case / "agents.yaml")})
    monkeypatch.setattr(benchmark, "BASE_DIRECTORY", tmp_path)
    monkeypatch.setattr(benchmark, "run_case", run)
    monkeypatch.setattr(sys, "argv", ["benchmark.py", "--cases", "uncertain/small", "--runs", "20"])
    benchmark.main()
    expected = [scenario.id for scenario in benchmark._environment_schedule(uncertain_spec, 20)]
    assert all(schedule == expected for mode, schedule in schedules.items() if mode != "goal_aware_planner")
    assert schedules["goal_aware_planner"] == []
    assert json.loads((uncertain_case / "results/run/planner.json").read_text()) == {"winning_strategy_count": 0, "selections": []}
    with (uncertain_case / "results/benchmark_results_uncertain_small_run.csv").open() as output:
        rows = list(csv.DictReader(output))
    assert len(rows) == 3
    assert all(int(row["goal_reached"]) == 18 and int(row["safe_failure"]) == 2 for row in rows)
