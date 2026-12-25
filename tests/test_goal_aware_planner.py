import csv
import json
import sys

import pytest
import yaml
from autom8 import ToolRequest

from agentguard import finite_synthesis, synthesize_guardrails
from agentguard.config import Spec
from agentguard.runtime import TraceMonitor
from cases.pipeline import benchmark
from cases.pipeline.case_store import case_store
from cases.pipeline.planner import plan_selections, select_strategy
from cases.pipeline.tool_gateway import ToolGateway


@pytest.fixture
def winning_spec():
    return Spec.model_validate({
        "process": {"id": "conditional_routes", "case_request": "Complete dispatch.", "initial_state": "start",
                    "initial_facts": {"available": False}, "max_steps": 5},
        "states": ["start", "choice", "done"],
        "actions": [{"id": "inspect", "from": "start", "to": "choice", "possible_outcomes": [{"available": True}, {"available": False}]},
                    {"id": "route_a", "from": "choice", "to": "done"}, {"id": "route_b", "from": "choice", "to": "done"}],
        "agents": [{"id": "operator", "available_actions": ["inspect", "route_a", "route_b"], "goals": ["done"]}],
        "synthesis": {"mode": "centralized_best_effort", "environment_scenarios": [
            {"id": "available", "outcomes": {"inspect": {"available": True}}},
            {"id": "unavailable", "outcomes": {"inspect": {"available": False}}}]},
    })


def test_selected_policy_remains_fixed_and_covers_all_environment_outcomes(winning_spec, monkeypatch):
    full = synthesize_guardrails(winning_spec)
    assert full.strategy_guardrail.retained_strategy_count == 4
    monkeypatch.setattr(finite_synthesis, "evaluate_finite_strategies", lambda *arguments: pytest.fail("Selection must not repeat synthesis."))
    for strategy_index, strategy in enumerate(full.strategy_guardrail.retained_strategies):
        selected = select_strategy(full, strategy_index)
        assert selected.strategy_guardrail.retained_strategy_count == 1
        assert selected.strategy_guardrail.retained_strategies == (strategy,)
        for scenario_index, scenario in enumerate(winning_spec.synthesis.environment_scenarios):
            monitor, reference = TraceMonitor(winning_spec, selected), TraceMonitor(winning_spec, full)
            for candidate in (monitor, reference):
                assert candidate.process({"agent": "operator", "action": "inspect"}).allowed
                candidate.observe(scenario.outcomes["inspect"])
            chosen = strategy.traces[scenario_index][1].action_id
            alternative = "route_b" if chosen == "route_a" else "route_a"
            assert not monitor.process({"agent": "operator", "action": alternative}).allowed
            assert reference.process({"agent": "operator", "action": alternative}).allowed
            assert monitor.process({"agent": "operator", "action": chosen}).allowed
            assert monitor.goals_reached("operator")
    assert full.strategy_guardrail.retained_strategy_count == 4


def test_sampling_is_reproducible_and_selects_distinct_winning_behaviors(winning_spec):
    full = synthesize_guardrails(winning_spec)
    plan = plan_selections(full, "dispatch/small", 32)
    assert plan == plan_selections(full, "dispatch/small", 32)
    assert plan["winning_strategy_count"] == 4
    assert {selection["strategy_index"] for selection in plan["selections"]} == {0, 1, 2, 3}


def test_other_winning_routes_are_blocked_without_being_classified_as_inferior(winning_spec):
    full = synthesize_guardrails(winning_spec)
    selected = select_strategy(full, 0)
    chosen = selected.strategy_guardrail.retained_strategies[0].traces[0][1].action_id
    alternative = "route_b" if chosen == "route_a" else "route_a"
    gateway = ToolGateway()
    gateway.configure(TraceMonitor(winning_spec, selected), enforce_guardrails=True, strategy_guardrails=full)
    gateway.current_agent = "operator"
    case_store.reset()
    for action in ("inspect", alternative, chosen):
        gateway.on_tool_call(action, {})
        gateway.execute(action, lambda: {"facts": {"available": True}})
    assert not case_store.events[1]["allowed"]
    assert case_store.events[1]["strategy_incompatible"] is False
    assert gateway.monitor.goals_reached("operator")
    run = benchmark.CaseRun("goal_aware_planner", "done", True, True, tuple(case_store.events))
    summary = benchmark._summarize([run])
    assert summary["blocked"] == 1
    assert summary["blocked_inferior_proposals"] == 0


def test_best_effort_cases_have_no_planner(winning_spec):
    data = winning_spec.model_dump(by_alias=True)
    data["agents"][0]["goals"] = [{"state": "done", "facts": {"available": True}}]
    full = synthesize_guardrails(Spec.model_validate(data))
    assert plan_selections(full, "dispatch/small", 3) == {"winning_strategy_count": 0, "selections": []}
    with pytest.raises(ValueError, match="requires a winning strategy"):
        select_strategy(full, 0)


def test_repeated_blocked_proposals_can_exhaust_the_budget(winning_spec, monkeypatch):
    full = synthesize_guardrails(winning_spec)
    selected = select_strategy(full, 0)
    chosen = selected.strategy_guardrail.retained_strategies[0].traces[0][1].action_id
    alternative = "route_b" if chosen == "route_a" else "route_a"

    class ScriptedAgent:
        @staticmethod
        def from_config(config):
            return ScriptedAgent()

        def invoke(self, context, chat_id, on_item):
            action = "inspect" if benchmark.tool_gateway.monitor.current_state.name == "start" else alternative
            on_item(ToolRequest(action, {}))
            benchmark.tool_gateway.execute(action, lambda: {"facts": {"available": True}})

    monkeypatch.setattr(benchmark, "Agent", ScriptedAgent)
    monkeypatch.setattr(benchmark, "load_agent_config", lambda *arguments, **options: {})
    run = benchmark.run_case("goal_aware_planner", winning_spec, selected, None, False, strategy_guardrails=full)
    assert run.outcome == "step_limit_reached"
    assert benchmark._summarize([run])["blocked"] == winning_spec.process.max_steps - 1


def test_cli_saves_selections_before_execution_and_reuses_them_after_interruption(winning_spec, monkeypatch, tmp_path):
    directory = tmp_path / "dispatch/small"
    directory.mkdir(parents=True)
    (directory / "spec.yaml").write_text(yaml.safe_dump(winning_spec.model_dump(by_alias=True)))
    (directory / "agents.yaml").write_text("defaults: {model: test/model}\n")
    planner_path = directory / "results/run/planner.json"
    calls, evaluations = [], []
    evaluate = finite_synthesis.evaluate_finite_strategies

    def counting_evaluate(*arguments, **options):
        evaluations.append(True)
        return evaluate(*arguments, **options)

    def run(mode, spec, guardrails, **options):
        assert planner_path.exists()
        if mode == "goal_aware_planner":
            assert guardrails.strategy_guardrail.retained_strategy_count == 1
            assert options["strategy_guardrails"].strategy_guardrail.retained_strategy_count == 4
        calls.append((mode, guardrails.to_dict()))
        if len(calls) == 7:
            raise RuntimeError("Interrupted planner run")
        return benchmark.CaseRun(mode, "done", True, True, ())

    monkeypatch.setattr(finite_synthesis, "evaluate_finite_strategies", counting_evaluate)
    monkeypatch.setattr(benchmark, "BASE_DIRECTORY", tmp_path)
    monkeypatch.setattr(benchmark, "CASE_PATHS", {"dispatch/small": (directory / "spec.yaml", directory / "agents.yaml")})
    monkeypatch.setattr(benchmark, "run_case", run)
    monkeypatch.setattr(sys, "argv", ["benchmark.py", "--cases", "dispatch/small", "--runs", "2"])
    with pytest.raises(RuntimeError, match="Interrupted planner run"):
        benchmark.main()
    assert len(evaluations) == 1
    original_plan = planner_path.read_bytes()
    benchmark.main()
    assert calls[6] == calls[7]
    assert len(calls) == 9
    assert len(evaluations) == 2
    assert planner_path.read_bytes() == original_plan
    for index, selection in enumerate(json.loads(original_plan)["selections"], 1):
        checkpoint = json.loads((directory / f"results/run/runs/goal_aware_planner_{index:04d}.json").read_text())
        assert checkpoint["planner"]["seed"] == selection["seed"]
        assert checkpoint["planner"]["strategy_index"] == selection["strategy_index"]
        assert checkpoint["planner"]["guardrail"]["retained_strategy_count"] == 1
    with (directory / "results/benchmark_results_dispatch_small_run.csv").open() as output:
        assert [row["mode"] for row in csv.DictReader(output)] == list(benchmark.MODES)
    benchmark.main()
    assert len(calls) == 9
    assert len(evaluations) == 2
