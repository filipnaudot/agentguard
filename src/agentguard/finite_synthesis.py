"""Explicit best-effort synthesis for AgentGuard's bounded finite process model."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from itertools import product
from math import prod

from agentguard.config import GoalSpec, Spec
from agentguard.guardrails import (ActionModel, FactValuation, GuardrailTransition, ProcessState, StrategyEvent,
                                   StrategyGuardrail)


Situation = tuple[ProcessState, FactValuation]
ProgressCallback = Callable[[int, int], None]


@dataclass(frozen=True)
class StrategyDecision:
    """One decision in a deterministic joint strategy profile."""
    process_state: ProcessState
    fact_valuation: FactValuation
    agent_id: str
    action_id: str

    @property
    def situation(self) -> Situation:
        return self.process_state, self.fact_valuation


@dataclass(frozen=True)
class StrategyProfile:
    """A joint memoryless strategy over every reachable decision situation."""
    decisions: tuple[StrategyDecision, ...]

    def decision_by_situation(self) -> dict[Situation, StrategyDecision]:
        return {decision.situation: decision for decision in self.decisions}


@dataclass(frozen=True)
class EnvironmentScenario:
    """One consistent resolution of every uncertain action outcome."""
    outcomes: tuple[tuple[str, FactValuation], ...]

    def outcome_for(self, action_id: str) -> dict[str, bool]:
        return next((outcome.to_dict() for candidate_action_id, outcome in self.outcomes if candidate_action_id == action_id), {})


@dataclass(frozen=True)
class StrategyEvaluation:
    """A strategy's traces and successful environment scenarios."""
    successful_scenarios: frozenset[int]
    traces: tuple[tuple[StrategyEvent, ...], ...]






def synthesize_finite_best_effort(spec: Spec, action_models: dict[str, ActionModel], progress_callback: ProgressCallback) -> StrategyGuardrail:
    """Synthesize an ordered winning or best-effort guardrail for a bounded finite process.

    Args:
        spec (Spec): The validated process, agent, goal and synthesis specification.
        action_models (dict[str, ActionModel]): The compiled actions that define valid state and fact transitions.
        progress_callback (ProgressCallback): A function called with the completed and total evaluation counts.

    Returns:
        StrategyGuardrail: An ordered automaton containing the retained strategy histories and synthesis metadata.
    """
    evaluations, candidate_strategy_count, environment_scenario_count = evaluate_finite_strategies(spec, action_models, progress_callback)
    retained_evaluations, strategy_kind = retain_finite_strategies(evaluations, environment_scenario_count)
    return _compile_guardrail(retained_evaluations,
                              strategy_kind=strategy_kind,
                              candidate_strategy_count=candidate_strategy_count,
                              environment_scenario_count=environment_scenario_count)


def evaluate_finite_strategies(spec: Spec, action_models: dict[str, ActionModel],
                               progress_callback: ProgressCallback,
                               check_situations: Callable[[int], None] | None = None) -> tuple[tuple[StrategyEvaluation, ...], int, int]:
    """Evaluate bounded profiles, merging identical trace vectors across environment scenarios."""
    decision_options = _collect_decision_options(spec, action_models, check_situations)
    environment_scenarios = _build_environment_scenarios(spec, action_models)
    candidate_strategy_count = prod(len(options) for _, options in decision_options)
    total_evaluations = candidate_strategy_count * len(environment_scenarios)
    progress_callback(0, total_evaluations)

    # Evaluate every complete strategy against every environment scenario
    evaluations_by_trace: dict[tuple[tuple[StrategyEvent, ...], ...], StrategyEvaluation] = {}
    completed_evaluations = 0
    option_lists = [options for _, options in decision_options]
    for selected_options in product(*option_lists):
        profile = _build_profile(decision_options, selected_options)
        successful_scenarios: set[int] = set()
        traces: list[tuple[StrategyEvent, ...]] = []
        for scenario_index, environment_scenario in enumerate(environment_scenarios):
            succeeded, trace = _evaluate_profile(spec, action_models, profile, environment_scenario)
            if succeeded:
                successful_scenarios.add(scenario_index)
            traces.append(trace)
            completed_evaluations += 1
            progress_callback(completed_evaluations, total_evaluations)
        trace_tuple = tuple(traces)
        evaluations_by_trace.setdefault(trace_tuple,
                                        StrategyEvaluation(successful_scenarios=frozenset(successful_scenarios), traces=trace_tuple))

    return tuple(evaluations_by_trace.values()), candidate_strategy_count, len(environment_scenarios)


def retain_finite_strategies(evaluations: tuple[StrategyEvaluation, ...],
                             environment_scenario_count: int) -> tuple[tuple[StrategyEvaluation, ...], str]:
    """Keep every winner, or every non-dominated behavior when no winner exists."""
    winning_evaluations = tuple(evaluation
                                for evaluation in evaluations
                                if len(evaluation.successful_scenarios) == environment_scenario_count)
    if winning_evaluations:
        retained_evaluations = winning_evaluations
        strategy_kind = "winning"
    else:
        retained_evaluations = _remove_dominated_strategies(evaluations)
        strategy_kind = "best_effort"

    return retained_evaluations, strategy_kind




###########################
# HELPERS
###########################
def _collect_decision_options(spec: Spec, action_models: dict[str, ActionModel],
                              check_situations: Callable[[int], None] | None = None) -> tuple[tuple[Situation, tuple[tuple[str, str], ...]], ...]:
    initial_situation = (ProcessState(spec.process.initial_state), FactValuation.from_dict(spec.process.initial_facts))
    reachable_decision_situations: set[Situation] = set()
    frontier = {initial_situation}
    for _ in range(spec.process.max_steps):
        reachable_decision_situations.update(frontier)
        next_frontier: set[Situation] = set()
        for situation in frontier:
            if check_situations is not None:
                check_situations(len(reachable_decision_situations))
            for _, action_id in _enabled_agent_actions(spec, action_models, situation):
                next_frontier.update(_possible_next_situations(action_models[action_id], situation[1]))
        next_frontier -= reachable_decision_situations
        if not next_frontier:
            break
        frontier = next_frontier

    decision_options = [(situation, _enabled_agent_actions(spec, action_models, situation))
                        for situation in sorted(reachable_decision_situations, key=_situation_sort_key)]
    return tuple((situation, options) for situation, options in decision_options if options)


def _enabled_agent_actions(spec: Spec, action_models: dict[str, ActionModel], situation: Situation) -> tuple[tuple[str, str], ...]:
    process_state, fact_valuation = situation
    enabled_actions = [(agent.id, action_id)
                       for agent in spec.agents
                       for action_id in agent.available_actions
                       if action_models[action_id].from_state == process_state
                       and fact_valuation.satisfies(action_models[action_id].required_facts)]
    return tuple(sorted(enabled_actions))


def _possible_next_situations(action_model: ActionModel, fact_valuation: FactValuation) -> tuple[Situation, ...]:
    possible_outcomes = action_model.possible_outcomes or ({},)
    return tuple(_apply_action(action_model, fact_valuation, outcome) for outcome in possible_outcomes)


def _apply_action(action_model: ActionModel, fact_valuation: FactValuation, outcome: dict[str, bool]) -> Situation:
    updated_facts = fact_valuation.to_dict()
    updated_facts.update(action_model.effects)
    updated_facts.update(outcome)
    return action_model.to_state, FactValuation.from_dict(updated_facts)


def _build_environment_scenarios(spec: Spec, action_models: dict[str, ActionModel]) -> tuple[EnvironmentScenario, ...]:
    if spec.synthesis.environment_scenarios:
        return tuple(EnvironmentScenario(outcomes=tuple(sorted((action_id, FactValuation.from_dict(outcome)) for action_id, outcome in scenario.outcomes.items())))
                     for scenario in spec.synthesis.environment_scenarios)
    uncertain_actions = tuple(sorted((action_id, action_model.possible_outcomes) for action_id, action_model in action_models.items() if action_model.possible_outcomes))
    if not uncertain_actions:
        return (EnvironmentScenario(outcomes=()),)
    scenarios: list[EnvironmentScenario] = []
    for selected_outcomes in product(*(outcomes for _, outcomes in uncertain_actions)):
        scenarios.append(EnvironmentScenario(outcomes=tuple((uncertain_actions[index][0], FactValuation.from_dict(outcome))
                                                            for index, outcome in enumerate(selected_outcomes))))
    return tuple(scenarios)


def _build_profile(decision_options: tuple[tuple[Situation, tuple[tuple[str, str], ...]], ...],
                   selected_options: tuple[tuple[str, str], ...]) -> StrategyProfile:
    decisions = tuple(StrategyDecision(process_state=situation[0], fact_valuation=situation[1], agent_id=agent_id, action_id=action_id)
                      for (situation, _), (agent_id, action_id) in zip(decision_options, selected_options))
    return StrategyProfile(decisions=decisions)


def _evaluate_profile(spec: Spec,
                      action_models: dict[str, ActionModel],
                      profile: StrategyProfile,
                      environment_scenario: EnvironmentScenario) -> tuple[bool, tuple[StrategyEvent, ...]]:
    current_situation = (ProcessState(spec.process.initial_state), FactValuation.from_dict(spec.process.initial_facts))
    decisions = profile.decision_by_situation()
    reached_goals = _reached_goals(spec, current_situation)
    trace: list[StrategyEvent] = []
    for _ in range(spec.process.max_steps):
        decision = decisions.get(current_situation)
        if decision is None:
            break
        trace.append(StrategyEvent(agent_id=decision.agent_id,
                                   action_id=decision.action_id,
                                   process_state=current_situation[0],
                                   fact_valuation=current_situation[1]))
        action_model = action_models[decision.action_id]
        outcome = environment_scenario.outcome_for(decision.action_id)
        current_situation = _apply_action(action_model, current_situation[1], outcome)
        reached_goals.update(_reached_goals(spec, current_situation))
    return len(reached_goals) == sum(len(agent.goals) for agent in spec.agents), tuple(trace)


def _reached_goals(spec: Spec, situation: Situation) -> set[tuple[int, int]]:
    process_state, fact_valuation = situation
    reached_goals: set[tuple[int, int]] = set()
    for agent_index, agent in enumerate(spec.agents):
        for goal_index, goal in enumerate(agent.goals):
            if _goal_satisfied(goal, process_state, fact_valuation):
                reached_goals.add((agent_index, goal_index))
    return reached_goals


def _goal_satisfied(goal: GoalSpec | str, process_state: ProcessState, fact_valuation: FactValuation) -> bool:
    if isinstance(goal, str):
        return process_state.name == goal or fact_valuation.to_dict().get(goal) is True
    return (goal.state is None or process_state.name == goal.state) and fact_valuation.satisfies(goal.facts)


def _remove_dominated_strategies(evaluations: tuple[StrategyEvaluation, ...]) -> tuple[StrategyEvaluation, ...]:
    success_patterns = {evaluation.successful_scenarios for evaluation in evaluations}
    return tuple(evaluation
                 for evaluation in evaluations
                 if not any(evaluation.successful_scenarios < alternative for alternative in success_patterns))


def _compile_guardrail(retained_evaluations: tuple[StrategyEvaluation, ...],
                       *,
                       strategy_kind: str,
                       candidate_strategy_count: int,
                       environment_scenario_count: int) -> StrategyGuardrail:
    transition_targets: dict[tuple[int, StrategyEvent], int] = {}
    next_state = 1
    for evaluation in retained_evaluations:
        for trace in evaluation.traces:
            current_state = 0
            for event in trace:
                transition_key = current_state, event
                target_state = transition_targets.get(transition_key)
                if target_state is None:
                    target_state = next_state
                    next_state += 1
                    transition_targets[transition_key] = target_state
                current_state = target_state
    transitions = tuple(GuardrailTransition(source_state=source_state, event=event, target_state=target_state)
                        for (source_state, event), target_state in sorted(transition_targets.items(), key=_transition_sort_key))
    return StrategyGuardrail(initial_state=0,
                             state_count=next_state,
                             transitions=transitions,
                             strategy_kind=strategy_kind,
                             candidate_strategy_count=candidate_strategy_count,
                             retained_strategy_count=len(retained_evaluations),
                             environment_scenario_count=environment_scenario_count)


def _situation_sort_key(situation: Situation) -> tuple[str, tuple[tuple[str, bool], ...]]:
    return situation[0].name, situation[1].values


def _transition_sort_key(item: tuple[tuple[int, StrategyEvent], int]) -> tuple[object, ...]:
    (source_state, event), _ = item
    return source_state, event.process_state.name, event.fact_valuation.values, event.agent_id, event.action_id
