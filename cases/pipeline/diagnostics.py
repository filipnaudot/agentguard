"""Concrete witnesses for repairing generated process models."""

import json

from agentguard.finite_synthesis import _apply_action, _enabled_agent_actions, _reached_goals
from agentguard.guardrails import FactValuation, ProcessState


def goal_record(spec, agent_index, goal_index) -> dict:
    goal = spec.agents[agent_index].goals[goal_index]
    return {"agent": spec.agents[agent_index].id, "goal_index": goal_index,
            "requirement": goal if isinstance(goal, str) else goal.model_dump(exclude_none=True)}


def unreachable_goals(spec, situations, reached_goals) -> list[dict]:
    diagnostics = []
    for agent_index, agent in enumerate(spec.agents):
        for goal_index, goal in enumerate(agent.goals):
            if (agent_index, goal_index) in reached_goals:
                continue
            item = goal_record(spec, agent_index, goal_index)
            if not isinstance(goal, str):
                candidates = [(state, facts) for state, facts in situations if goal.state is None or state.name == goal.state]
                if candidates:
                    state, facts = min(candidates, key=lambda pair: (sum(pair[1].to_dict().get(name) != value for name, value in goal.facts.items()),
                                                                     pair[0].name, pair[1].values))
                    item["closest_situation"] = {"state": state.name, "facts": facts.to_dict()}
                    item["missing_facts"] = {name: value for name, value in goal.facts.items() if facts.to_dict().get(name) != value}
                else:
                    item["reason"] = "The required goal state is unreachable."
            diagnostics.append(item)
    return diagnostics


def scenario_errors(spec) -> list[str]:
    """Find declared uncertainty that no environment scenario realizes."""
    scenarios = spec.synthesis.environment_scenarios
    if not scenarios:
        return []
    errors, first_scenarios = [], {}
    for scenario in scenarios:
        outcomes = json.dumps(scenario.outcomes, sort_keys=True)
        if outcomes not in first_scenarios:
            first_scenarios[outcomes] = scenario.id
        else:
            errors.append(f"Environment scenarios {first_scenarios[outcomes]!r} and {scenario.id!r} have identical outcomes; "
                          "each must represent a different situation.")
    for action in spec.actions:
        for outcome in action.possible_outcomes:
            if all(scenario.outcomes[action.id] != outcome for scenario in scenarios):
                errors.append(f"Outcome {json.dumps(outcome)} of action {action.id!r} occurs in no environment scenario. "
                              "Include a scenario where it occurs, or model the action as deterministic.")
    return errors


def goal_conflict(report) -> str:
    """Explain why no strategy succeeds in any scenario."""
    if report["goal_diagnostics"]:
        goals = "; ".join(f"{item['agent']} requires {json.dumps(item['requirement'])}" for item in report["goal_diagnostics"])
        return f"No strategy can succeed because these goals are unreachable: {goals}."
    unmet = "; ".join(f"{item['agent']} requires {json.dumps(item['requirement'])}"
                      for item in report["strategy_diagnostics"]["failure_example"]["unmet_goals"])
    return ("Each goal is reachable separately, but no strategy achieves all of them in even one environment scenario. All goals are required; "
            f"if they describe alternative routes, use one goal for their shared business result. One run still misses: {unmet}.")


def strategy_diagnostics(spec, actions, scenarios, evaluations, retained, check_limits) -> dict:
    winning = [evaluation for evaluation in retained if len(evaluation.successful_scenarios) == len(scenarios)]
    examples = [{"scenario_actions": [[event.action_id for event in trace] for trace in evaluation.traces[:5]]} for evaluation in winning[:5]]
    scenario_ids = [scenario.id for scenario in spec.synthesis.environment_scenarios] or [f"scenario_{index}" for index in range(len(scenarios))]
    result = {"scenario_order": scenario_ids[:5], "scenario_trace_limit": 5, "winning_examples": examples, "winning_example_limit": 5,
              "maximum_successful_scenarios": max(len(evaluation.successful_scenarios) for evaluation in evaluations)}
    failing = [evaluation for evaluation in evaluations if len(evaluation.successful_scenarios) < len(scenarios)]
    if not failing:
        return result
    example = max(failing, key=lambda evaluation: (len(evaluation.successful_scenarios), max(map(len, evaluation.traces))))
    scenario_index = next(index for index in range(len(scenarios)) if index not in example.successful_scenarios)
    situation = ProcessState(spec.process.initial_state), FactValuation.from_dict(spec.process.initial_facts)
    reached_goals = _reached_goals(spec, situation)
    steps = []
    for event in example.traces[scenario_index]:
        check_limits()
        situation = _apply_action(actions[event.action_id], situation[1], scenarios[scenario_index].outcome_for(event.action_id))
        reached_goals.update(_reached_goals(spec, situation))
        steps.append({"action": event.action_id, "state_after": situation[0].name, "facts_after": situation[1].to_dict()})
    enabled = _enabled_agent_actions(spec, actions, situation)
    nonterminal = any(action.from_state == situation[0].name for action in spec.actions)
    result["failure_example"] = {"scenario_index": scenario_index, "steps": steps,
                                 "final_state": situation[0].name, "final_facts": situation[1].to_dict(),
                                 "ending": "step_limit" if enabled else "deadlock" if nonterminal else "terminal",
                                 "unmet_goals": [goal_record(spec, agent_index, goal_index)
                                                 for agent_index, agent in enumerate(spec.agents) for goal_index in range(len(agent.goals))
                                                 if (agent_index, goal_index) not in reached_goals]}
    result["failure_example"]["disabled_actions"] = [
        {"action": action.action_id, "missing_facts": {name: value for name, value in action.required_facts.items()
                                                       if situation[1].to_dict().get(name) != value}}
        for action in actions.values() if action.from_state == situation[0] and not situation[1].satisfies(action.required_facts)]
    return result
