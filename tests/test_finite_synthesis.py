from agentguard.config import Spec
from agentguard.guardrails import (FactValuation, GuardrailSet, GuardrailTransition, ProcessState, StrategyEvent,
                                   StrategyGuardrail)
from agentguard.runtime import TraceMonitor
from agentguard.synthesis import synthesize_guardrails


def _single_decision_spec(environment_scenarios: list[dict[str, object]]) -> Spec:
    return Spec.model_validate({"process": {"id": "dominance", "initial_state": "choose", "max_steps": 2,
                                             "initial_facts": {"goal_reached": False}},
                                "states": ["choose", "done"],
                                "actions": [{"id": "choose_a", "from": "choose", "to": "done",
                                             "possible_outcomes": [{"goal_reached": True}, {"goal_reached": False}]},
                                            {"id": "choose_b", "from": "choose", "to": "done",
                                             "possible_outcomes": [{"goal_reached": True}, {"goal_reached": False}]}],
                                "agents": [{"id": "agent", "available_actions": ["choose_a", "choose_b"],
                                            "goals": [{"facts": {"goal_reached": True}}]}],
                                "synthesis": {"mode": "centralized_best_effort",
                                              "environment_scenarios": environment_scenarios}})


def test_dominated_strategy_is_removed_when_no_strategy_is_winning() -> None:
    spec = _single_decision_spec([{"id": "both_succeed",
                                  "outcomes": {"choose_a": {"goal_reached": True}, "choose_b": {"goal_reached": True}}},
                                 {"id": "only_a_succeeds",
                                  "outcomes": {"choose_a": {"goal_reached": True}, "choose_b": {"goal_reached": False}}},
                                 {"id": "neither_succeeds",
                                  "outcomes": {"choose_a": {"goal_reached": False}, "choose_b": {"goal_reached": False}}}])

    guardrails = synthesize_guardrails(spec)
    strategy_guardrail = guardrails.strategy_guardrail

    assert strategy_guardrail is not None
    assert strategy_guardrail.strategy_kind == "best_effort"
    assert strategy_guardrail.retained_strategy_count == 1
    assert {transition.event.action_id for transition in strategy_guardrail.transitions} == {"choose_a"}


def test_incomparable_best_effort_strategies_are_both_retained() -> None:
    spec = _single_decision_spec([{"id": "only_a_succeeds",
                                  "outcomes": {"choose_a": {"goal_reached": True}, "choose_b": {"goal_reached": False}}},
                                 {"id": "only_b_succeeds",
                                  "outcomes": {"choose_a": {"goal_reached": False}, "choose_b": {"goal_reached": True}}},
                                 {"id": "neither_succeeds",
                                  "outcomes": {"choose_a": {"goal_reached": False}, "choose_b": {"goal_reached": False}}}])

    guardrails = synthesize_guardrails(spec)
    strategy_guardrail = guardrails.strategy_guardrail

    assert strategy_guardrail is not None
    assert strategy_guardrail.strategy_kind == "best_effort"
    assert strategy_guardrail.retained_strategy_count == 2
    assert {transition.event.action_id for transition in strategy_guardrail.transitions} == {"choose_a", "choose_b"}


def test_monitor_does_not_mix_two_ordered_strategies() -> None:
    spec = Spec.model_validate({"process": {"id": "ordered", "initial_state": "first", "max_steps": 2},
                                "states": ["first", "second", "done"],
                                "actions": [{"id": "a_first", "from": "first", "to": "second"},
                                            {"id": "b_first", "from": "first", "to": "second"},
                                            {"id": "a_second", "from": "second", "to": "done"},
                                            {"id": "b_second", "from": "second", "to": "done"}],
                                "agents": [{"id": "agent", "available_actions": ["a_first", "b_first", "a_second", "b_second"],
                                            "goals": [{"state": "done"}]}],
                                "synthesis": {"mode": "basic"}})
    basic_guardrails = synthesize_guardrails(spec)
    first_state = ProcessState("first")
    second_state = ProcessState("second")
    initial_facts = FactValuation.from_dict({})
    strategy_guardrail = StrategyGuardrail(initial_state=0,
                                           state_count=5,
                                           transitions=(GuardrailTransition(0, StrategyEvent("agent", "a_first", first_state, initial_facts), 1),
                                                        GuardrailTransition(0, StrategyEvent("agent", "b_first", first_state, initial_facts), 2),
                                                        GuardrailTransition(1, StrategyEvent("agent", "a_second", second_state, initial_facts), 3),
                                                        GuardrailTransition(2, StrategyEvent("agent", "b_second", second_state, initial_facts), 4)),
                                           strategy_kind="winning",
                                           candidate_strategy_count=2,
                                           retained_strategy_count=2,
                                           environment_scenario_count=1)
    ordered_guardrails = GuardrailSet(process_id="ordered",
                                      synthesis_mode="centralized_best_effort",
                                      action_models=basic_guardrails.action_models,
                                      policies_by_agent={},
                                      strategy_guardrail=strategy_guardrail)
    monitor = TraceMonitor(spec, ordered_guardrails)

    assert monitor.process({"agent": "agent", "action": "a_first"}).allowed
    rejected_result = monitor.process({"agent": "agent", "action": "b_second"})
    assert not rejected_result.allowed
    assert rejected_result.reason is not None
    assert "inconsistent with every retained strategy" in rejected_result.reason
    assert monitor.process({"agent": "agent", "action": "a_second"}).allowed


def test_observed_outcome_selects_the_matching_strategy_branch() -> None:
    spec = Spec.model_validate({"process": {"id": "outcome_branch", "initial_state": "start", "max_steps": 2,
                                             "initial_facts": {"signal": False, "goal_reached": False}},
                                "states": ["start", "decide", "done"],
                                "actions": [{"id": "inspect", "from": "start", "to": "decide",
                                             "possible_outcomes": [{"signal": True}, {"signal": False}]},
                                            {"id": "handle_positive", "from": "decide", "to": "done",
                                             "preconditions": {"signal": True}, "effects": {"goal_reached": True}},
                                            {"id": "handle_negative", "from": "decide", "to": "done",
                                             "preconditions": {"signal": False}, "effects": {"goal_reached": True}}],
                                "agents": [{"id": "agent", "available_actions": ["inspect", "handle_positive", "handle_negative"],
                                            "goals": [{"facts": {"goal_reached": True}}]}],
                                "synthesis": {"mode": "centralized_best_effort"}})
    guardrails = synthesize_guardrails(spec)
    monitor = TraceMonitor(spec, guardrails)

    assert monitor.process({"agent": "agent", "action": "inspect"}).allowed
    monitor.observe({"signal": True})
    assert monitor.process({"agent": "agent", "action": "handle_positive"}).allowed


def test_synthesis_excludes_decisions_reached_after_the_final_step() -> None:
    spec = Spec.model_validate({"process": {"id": "bounded", "initial_state": "start", "max_steps": 1},
                                "states": ["start", "boundary", "done"],
                                "actions": [{"id": "first", "from": "start", "to": "boundary"},
                                            {"id": "unused_a", "from": "boundary", "to": "done"},
                                            {"id": "unused_b", "from": "boundary", "to": "done"}],
                                "agents": [{"id": "agent", "available_actions": ["first", "unused_a", "unused_b"],
                                            "goals": [{"state": "boundary"}]}],
                                "synthesis": {"mode": "centralized_best_effort"}})

    guardrails = synthesize_guardrails(spec)
    strategy_guardrail = guardrails.strategy_guardrail

    assert strategy_guardrail is not None
    assert strategy_guardrail.candidate_strategy_count == 1
    assert {transition.event.action_id for transition in strategy_guardrail.transitions} == {"first"}
