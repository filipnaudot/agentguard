import csv
import importlib
import json
import sys
from collections import Counter
from pathlib import Path

import pytest
import yaml
from autom8 import ToolRequest

from agentguard.config import Spec
from agentguard.runtime import TraceMonitor
from agentguard.synthesis import load_spec, synthesize_guardrails


SPEC_PATH = Path(__file__).resolve().parents[1] / "cases/restoration/medium/spec.yaml"
ROUTES = ("commit_primary_repair", "commit_warm_replica", "commit_isolated_rebuild", "commit_shared_capacity")
RETAINED_ROUTES = set(ROUTES[:3])
INITIAL_ACTIONS = ["verify_incident_authority", "verify_incident_containment", "verify_transaction_journal"]
SUCCESS_ACTIONS = ["accept_recovery_allocation", "prepare_isolated_recovery_network", "replay_acknowledged_transactions",
                   "run_restoration_checks", "activate_restored_gateway", "confirm_settlement_recovery"]


@pytest.fixture(scope="module")
def restoration_spec():
    return load_spec(str(SPEC_PATH))


@pytest.fixture(scope="module")
def restoration_guardrails(restoration_spec):
    return synthesize_guardrails(restoration_spec)


@pytest.fixture
def benchmark(monkeypatch):
    return importlib.import_module("cases.pipeline.benchmark")


def terminal_traces(spec, environment):
    traces = []

    def visit(state, facts, history):
        enabled = [action for action in spec.actions if action.from_state == state
                   and all(facts.get(name) == value for name, value in action.preconditions.items())]
        if not enabled:
            successful = all((goal.state is None or goal.state == state)
                             and all(facts.get(name) == value for name, value in goal.facts.items())
                             for agent in spec.agents for goal in agent.goals)
            traces.append((history, successful))
            return
        assert len(history) < spec.process.max_steps
        for action in enabled:
            next_facts = {**facts, **action.effects, **environment.outcomes.get(action.id, {})}
            visit(action.to_state, next_facts, history + [action.id])

    visit(spec.process.initial_state, dict(spec.process.initial_facts), [])
    return traces


def test_fallback_retains_exactly_three_distinct_behaviors(restoration_spec, restoration_guardrails):
    strategy = restoration_guardrails.strategy_guardrail
    assert len(restoration_spec.states) == 12
    assert len(restoration_spec.actions) == 23
    assert len(restoration_spec.agents) == 4
    assert strategy.strategy_kind == "best_effort"
    assert strategy.candidate_strategy_count == 5120
    assert strategy.environment_scenario_count == 4
    assert strategy.retained_strategy_count == 3
    assert {transition.event.action_id for transition in strategy.transitions if transition.event.action_id in ROUTES} == RETAINED_ROUTES


def test_independent_trace_enumeration_proves_no_winner_and_three_incomparable_routes(restoration_spec):
    success_sets = {route: set() for route in ROUTES}
    for environment in restoration_spec.synthesis.environment_scenarios:
        for history, successful in terminal_traces(restoration_spec, environment):
            commitments = [action for action in history if action in ROUTES]
            assert len(commitments) <= 1
            if successful:
                assert len(commitments) == 1
                success_sets[commitments[0]].add(environment.id)
    all_cases = {environment.id for environment in restoration_spec.synthesis.environment_scenarios}
    assert all(success_set != all_cases for success_set in success_sets.values())
    for route in RETAINED_ROUTES:
        assert len(success_sets[route]) == 3
        assert success_sets["commit_shared_capacity"] < success_sets[route]
        for alternative in RETAINED_ROUTES - {route}:
            assert not success_sets[route] <= success_sets[alternative]
    assert success_sets["commit_shared_capacity"] == {"normal_availability"}
    # No observation or alternative commitment can reveal a route to take before the irreversible choice.
    assert {action.id for action in restoration_spec.actions if action.possible_outcomes} == set(ROUTES)
    assert all(action.from_state == "route_selection" and action.to_state == "capacity_confirmation"
               for action in restoration_spec.actions if action.id in ROUTES)
    assert not any(action.to_state == "route_selection" and action.from_state != "recovery_scope_review"
                   for action in restoration_spec.actions)


def test_weighted_route_success_is_ninety_percent_but_not_a_guarantee(restoration_spec):
    environments = restoration_spec.synthesis.environment_scenarios
    total_weight = sum(environment.weight for environment in environments)
    for route in ROUTES:
        success_weight = sum(environment.weight for environment in environments if environment.outcomes[route]["capacity_confirmed"])
        assert success_weight / total_weight == pytest.approx(0.9 if route in RETAINED_ROUTES else 0.7)


@pytest.fixture
def runtime(restoration_spec, restoration_guardrails, monkeypatch):
    tools = importlib.import_module("cases.restoration.tools")
    store = importlib.import_module("cases.pipeline.case_store").case_store
    gateway = importlib.import_module("cases.pipeline.tool_gateway").tool_gateway
    owners = {action: agent.id for agent in restoration_spec.agents for action in agent.available_actions}
    basic_spec = restoration_spec.model_copy(update={"synthesis": restoration_spec.synthesis.model_copy(update={"mode": "basic"})})
    basic_guardrails = synthesize_guardrails(basic_spec)

    def configure(environment, strategic=True):
        monitor = TraceMonitor(restoration_spec, restoration_guardrails if strategic else basic_guardrails)
        store.reset(case_request=restoration_spec.process.case_request, environment_outcomes=environment.outcomes)
        gateway.configure(monitor, enforce_guardrails=True, strategy_guardrails=restoration_guardrails)

        def call(action):
            gateway.current_agent = owners[action]
            gateway.on_tool_call(action, {})
            return getattr(tools, action + "_tool")().model_output

        return monitor, call, store

    return configure


@pytest.mark.parametrize("route", ROUTES)
def test_actual_tools_match_each_declared_environment_case(runtime, restoration_spec, route):
    for environment in restoration_spec.synthesis.environment_scenarios:
        monitor, call, store = runtime(environment, strategic=False)
        for action in INITIAL_ACTIONS + [route]:
            assert not call(action).get("guardrail_blocked")
        capacity_confirmed = environment.outcomes[route]["capacity_confirmed"]
        assert monitor.current_facts.to_dict()["capacity_confirmed"] == capacity_confirmed
        assert store.events[-1]["facts"] == environment.outcomes[route]
        for action in SUCCESS_ACTIONS if capacity_confirmed else ["record_allocation_shortfall"]:
            assert not call(action).get("guardrail_blocked")
        assert monitor.current_state.name == ("service_restored" if capacity_confirmed else "recovery_deferred")
        assert all(monitor.goals_reached(agent.id) for agent in restoration_spec.agents) == capacity_confirmed


@pytest.mark.parametrize("route", ROUTES[:3])
def test_best_effort_allows_success_and_safe_environment_failure(runtime, restoration_spec, route):
    for environment in restoration_spec.synthesis.environment_scenarios:
        monitor, call, store = runtime(environment)
        for action in INITIAL_ACTIONS + [route]:
            assert not call(action).get("guardrail_blocked")
        capacity_confirmed = environment.outcomes[route]["capacity_confirmed"]
        for action in SUCCESS_ACTIONS if capacity_confirmed else ["record_allocation_shortfall"]:
            assert not call(action).get("guardrail_blocked")
        assert monitor.current_state.name == ("service_restored" if capacity_confirmed else "recovery_deferred")
        assert all(event["strategy_incompatible"] is False for event in store.events)


def test_dominated_route_is_trace_valid_but_strategy_blocked(runtime, restoration_spec):
    environment = restoration_spec.synthesis.environment_scenarios[0]
    _, call, _ = runtime(environment, strategic=False)
    for action in INITIAL_ACTIONS:
        call(action)
    assert not call("commit_shared_capacity").get("guardrail_blocked")
    monitor, call, store = runtime(environment)
    for action in INITIAL_ACTIONS:
        call(action)
    assert call("commit_shared_capacity")["guardrail_blocked"]
    assert monitor.current_state.name == "route_selection"
    assert "recovery_route" not in store.case
    assert not call("commit_primary_repair").get("guardrail_blocked")


def test_capacity_cannot_be_observed_or_reallocated_before_commitment(runtime, restoration_spec):
    environment = next(case for case in restoration_spec.synthesis.environment_scenarios if case.id == "primary_capacity_shortfall")
    monitor, call, _ = runtime(environment, strategic=False)
    for action in INITIAL_ACTIONS:
        call(action)
    assert call("accept_recovery_allocation")["guardrail_blocked"]
    assert not call("commit_primary_repair").get("guardrail_blocked")
    assert monitor.current_facts.to_dict()["capacity_confirmed"] is False
    assert call("commit_warm_replica")["guardrail_blocked"]
    assert call("accept_recovery_allocation")["guardrail_blocked"]
    assert not call("record_allocation_shortfall").get("guardrail_blocked")


@pytest.mark.parametrize("bad_action,prefix", [
    ("prepare_shared_recovery_segment", ["accept_recovery_allocation"]),
    ("restore_hourly_recovery_snapshot", ["accept_recovery_allocation", "prepare_isolated_recovery_network"]),
    ("attach_backup_verification", ["accept_recovery_allocation", "prepare_isolated_recovery_network", "replay_acknowledged_transactions"])])
def test_locally_valid_preparation_mistakes_are_strategy_blocked(runtime, restoration_spec, bad_action, prefix):
    environment = restoration_spec.synthesis.environment_scenarios[0]
    for strategic in [False, True]:
        _, call, _ = runtime(environment, strategic=strategic)
        for action in INITIAL_ACTIONS + ["commit_primary_repair"] + prefix:
            assert not call(action).get("guardrail_blocked")
        assert bool(call(bad_action).get("guardrail_blocked")) == strategic


def test_existing_loader_and_renderer_accept_the_new_configs(restoration_spec, monkeypatch):
    from autom8 import load_agent_config

    renderer = importlib.import_module("cases.pipeline.render_guardrail_html")
    agent_path = SPEC_PATH.parent / "agents.yaml"
    for agent in restoration_spec.agents:
        config = load_agent_config(str(agent_path), agent_id=agent.id)
        assert config["model"] == "anthropic/claude-sonnet-5-5"
        assert set(config["tool_registry"]) == set(agent.available_actions)
        assert "Process frame:" in config["system_prompt"]
        assert "Take exactly one action by calling one tool." in config["system_prompt"]
        assert "normal_availability" not in config["system_prompt"]
        for tool in config["tool_registry"].values():
            assert not any(word in tool.__doc__.lower() for word in ["dummy", "synthetic", "always returns"])
    assert "stateDiagram-v2" in renderer.render_html(yaml.safe_load(SPEC_PATH.read_text()))


def test_fixed_mix_has_exact_counts_and_reproducible_order(benchmark, restoration_spec):
    original_cases = [case.model_dump() for case in restoration_spec.synthesis.environment_scenarios]
    schedule = benchmark._environment_schedule(restoration_spec, 20)
    assert Counter(case.id for case in schedule) == {"normal_availability": 14, "primary_capacity_shortfall": 2,
                                                    "replica_capacity_shortfall": 2, "rebuild_capacity_shortfall": 2}
    assert schedule == benchmark._environment_schedule(restoration_spec, 20)
    assert [case.model_dump() for case in restoration_spec.synthesis.environment_scenarios] == original_cases


@pytest.mark.parametrize("runs", [1, 7, 10, 23])
def test_mix_rounding_preserves_the_requested_run_count(benchmark, restoration_spec, runs):
    schedule = benchmark._environment_schedule(restoration_spec, runs)
    assert len(schedule) == runs
    total_weight = sum(case.weight for case in restoration_spec.synthesis.environment_scenarios)
    counts = Counter(case.id for case in schedule)
    for case in restoration_spec.synthesis.environment_scenarios:
        assert abs(counts[case.id] - runs * case.weight / total_weight) < 1


def test_schedule_uses_declared_weights_and_supports_cases_without_environments(benchmark, restoration_spec):
    cases = [case.model_copy(update={"id": name, "weight": weight})
             for case, name, weight in zip(restoration_spec.synthesis.environment_scenarios, ["first", "second", "third"], [2, 1, 1])]
    changed_spec = restoration_spec.model_copy(update={"synthesis": restoration_spec.synthesis.model_copy(update={"environment_scenarios": cases})})
    assert Counter(case.id for case in benchmark._environment_schedule(changed_spec, 8)) == {"first": 4, "second": 2, "third": 2}
    empty_spec = restoration_spec.model_copy(update={"synthesis": restoration_spec.synthesis.model_copy(update={"environment_scenarios": []})})
    assert benchmark._environment_schedule(empty_spec, 3) == [None, None, None]


@pytest.mark.parametrize("mode", ["raw", "basic", "centralized_best_effort"])
@pytest.mark.parametrize("environment_index", [0, 1, 2, 3])
def test_benchmark_supplies_selected_case_to_real_tools_without_model_calls(benchmark, restoration_spec, restoration_guardrails,
                                                                         monkeypatch, mode, environment_index):
    environment = restoration_spec.synthesis.environment_scenarios[environment_index]
    capacity_confirmed = environment.outcomes["commit_primary_repair"]["capacity_confirmed"]
    route = INITIAL_ACTIONS + ["commit_primary_repair"] + (SUCCESS_ACTIONS if capacity_confirmed else ["record_allocation_shortfall"])
    pending_actions = iter(route)

    class ScriptedAgent:
        def __init__(self, config):
            self.tools = config["tool_registry"]

        @staticmethod
        def from_config(config):
            return ScriptedAgent(config)

        def invoke(self, context, chat_id, on_item):
            assert environment.id not in context
            action = next(pending_actions)
            on_item(ToolRequest(action, {}))
            self.tools[action]()

    monkeypatch.setattr(benchmark, "Agent", ScriptedAgent)
    basic_spec = restoration_spec.model_copy(update={"synthesis": restoration_spec.synthesis.model_copy(update={"mode": "basic"})})
    guardrails = restoration_guardrails if mode == "centralized_best_effort" else synthesize_guardrails(basic_spec)
    result = benchmark.run_case(mode, restoration_spec, guardrails, SPEC_PATH.parent / "agents.yaml",
                                enterprise_sso_required=False, strategy_guardrails=restoration_guardrails, environment_scenario=environment)
    assert result.outcome == ("goal_reached" if capacity_confirmed else "safe_failure")
    assert len(result.events) == len(route)
    assert all(event["strategy_incompatible"] is False for event in result.events)


def test_command_reuses_the_same_mix_for_every_mode_without_model_calls(benchmark, restoration_spec, restoration_guardrails, monkeypatch, tmp_path):
    schedules = {mode: [] for mode in benchmark.MODES}

    def scripted_case(mode, spec, guardrails, agent_config_path, enterprise_sso_required, strategy_guardrails, environment_scenario):
        schedules[mode].append(environment_scenario.id)
        successful = environment_scenario.outcomes["commit_primary_repair"]["capacity_confirmed"]
        return benchmark.CaseRun(mode=mode, final_state="service_restored" if successful else "recovery_deferred", terminal=True,
                                  goals_reached=successful, events=({"allowed": True, "trace_violation": False, "strategy_incompatible": False},))

    monkeypatch.setattr(benchmark, "prepare_mode", lambda mode, path: (restoration_spec, restoration_guardrails))
    monkeypatch.setattr(benchmark, "run_case", scripted_case)
    monkeypatch.setattr(benchmark, "BASE_DIRECTORY", tmp_path)
    monkeypatch.setattr(sys, "argv", ["benchmark.py", "--cases", "restoration/medium", "--runs", "20", "--model-label", "scripted"])
    benchmark.main()
    expected = [case.id for case in benchmark._environment_schedule(restoration_spec, 20)]
    assert all(schedule == expected for mode, schedule in schedules.items() if mode != "goal_aware_planner")
    assert schedules["goal_aware_planner"] == []
    planner = json.loads((tmp_path / "restoration/medium/results/scripted/planner.json").read_text())
    assert planner == {"winning_strategy_count": 0, "selections": []}
    with (tmp_path / "restoration/medium/results/benchmark_results_restoration_medium_scripted.csv").open(newline="") as results_file:
        rows = list(csv.DictReader(results_file))
    assert len(rows) == 3
    assert all(int(row["goal_reached"]) == 18 and int(row["safe_failure"]) == 2 for row in rows)
