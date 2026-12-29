"""Validate finite benchmark cases and save a static acceptance report."""

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from graphlib import CycleError, TopologicalSorter
from math import prod
from pathlib import Path
from time import monotonic

import yaml

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from agentguard.config import Spec
from agentguard.finite_synthesis import (_apply_action, _build_environment_scenarios, _enabled_agent_actions, _reached_goals,
                                        evaluate_finite_strategies, retain_finite_strategies)
from agentguard.guardrails import FactValuation, ProcessState, StrategyEvent
from agentguard.synthesis import _compile_actions
from cases.pipeline.case_config import CaseDraft, load_agent_config, validate_spec_structure
from cases.pipeline.diagnostics import goal_conflict, scenario_errors, strategy_diagnostics, unreachable_goals
from cases.pipeline.judge import judgment_status


CASE_DIRECTORY = Path(__file__).resolve().parents[1]
ACTION_COUNTS = {"small": (8, 12), "medium": (16, 24), "large": (32, 48), "extra_large": (64, 96)}
MAX_EVALUATIONS = 100000
MAX_SITUATIONS = 100000
EARLY_DECISIONS = 3
REPORT_START = "<!-- static-validation:start -->"
REPORT_END = "<!-- static-validation:end -->"



class AnalysisLimit(ValueError):
    pass



def describe_situations(situations: set) -> list[dict]:
    return [{"state": state.name, "facts": facts.to_dict()} for state, facts in sorted(situations, key=lambda item: (item[0].name, item[1].values))]


def explore_graph(spec, actions, scenarios, order, check_limits) -> dict:
    initial = ProcessState(spec.process.initial_state), FactValuation.from_dict(spec.process.initial_facts)
    goal_count = sum(len(agent.goals) for agent in spec.agents)
    nonterminal_states = {action.from_state for action in spec.actions}
    situations, deadlocks, unsuccessful_terminals, reached_actions, ever_reached_goals = set(), set(), set(), set(), set()
    longest_path = visited_nodes = 0
    for scenario in scenarios:
        nodes = {state: {} for state in order}
        nodes[initial[0].name][(initial[1], frozenset(_reached_goals(spec, initial)))] = 0
        for state in order:
            for (facts, reached_goals), depth in nodes[state].items():
                visited_nodes += 1
                check_limits()
                if visited_nodes > MAX_SITUATIONS:
                    raise AnalysisLimit(f"Graph exploration exceeds {MAX_SITUATIONS} scenario/state/fact/goal-history nodes.")
                situation = ProcessState(state), facts
                situations.add(situation)
                ever_reached_goals.update(reached_goals)
                longest_path = max(longest_path, depth)
                enabled = _enabled_agent_actions(spec, actions, situation)
                if not enabled:
                    if state in nonterminal_states:
                        deadlocks.add(situation)
                    elif len(reached_goals) != goal_count:
                        unsuccessful_terminals.add(situation)
                for _, action_id in enabled:
                    reached_actions.add(action_id)
                    next_state, next_facts = _apply_action(actions[action_id], facts, scenario.outcome_for(action_id))
                    next_goals = reached_goals | frozenset(_reached_goals(spec, (next_state, next_facts)))
                    target = nodes[next_state.name]
                    target[(next_facts, next_goals)] = max(target.get((next_facts, next_goals), 0), depth + 1)
    reached_states = {state.name for state, _ in situations}
    return {"reachable_states": len(reached_states), "reachable_actions": len(reached_actions), "reachable_state_facts": len(situations),
            "unreachable_states": sorted(set(spec.states) - reached_states), "unreachable_actions": sorted(set(actions) - reached_actions),
            "deadlocks": describe_situations(deadlocks), "unsuccessful_terminals": describe_situations(unsuccessful_terminals),
            "longest_path": longest_path, "step_budget": spec.process.max_steps, "blocked_slack": spec.process.max_steps - longest_path,
            "goal_diagnostics": unreachable_goals(spec, situations, ever_reached_goals)}


def intervention_metrics(spec, actions, retained, check_limits) -> dict:
    transitions, remaining = {}, {}
    parents = [(0, None)]
    for evaluation in retained:
        for trace in evaluation.traces:
            history_state = 0
            for index, event in enumerate(trace):
                check_limits()
                context = history_state, event.process_state, event.fact_valuation
                remaining[context] = max(remaining.get(context, 0), len(trace) - index - 1)
                key = history_state, event
                if key not in transitions:
                    transitions[key] = len(parents)
                    parents.append((history_state, event))
                history_state = transitions[key]
                if max(len(parents), len(remaining)) > MAX_SITUATIONS:
                    raise AnalysisLimit(f"Retained history graph exceeds {MAX_SITUATIONS} nodes.")
    excluded_count = early_count = 0
    excluded_actions, witnesses, choice_points = set(), [], []
    for (history_state, state, facts), decisions_left in remaining.items():
        check_limits()
        retained_actions = []
        for agent_id, action_id in _enabled_agent_actions(spec, actions, (state, facts)):
            if (history_state, StrategyEvent(agent_id, action_id, state, facts)) in transitions:
                retained_actions.append(action_id)
                continue
            excluded_count += 1
            early_count += decisions_left >= EARLY_DECISIONS
            excluded_actions.add(action_id)
            if len(witnesses) < 20:
                prefix, parent = [], history_state
                while parent:
                    parent, event = parents[parent]
                    prefix.append(event.action_id)
                witnesses.append({"prefix": prefix[::-1], "state": state.name, "facts": facts.to_dict(), "agent": agent_id,
                                  "action": action_id, "remaining_retained_decisions": decisions_left})
        if len(retained_actions) > 1 and len(choice_points) < 5:
            choice_points.append({"state": state.name, "facts": facts.to_dict(), "allowed_actions": retained_actions})
    return {"excluded_legal_choices": excluded_count, "excluded_legal_actions": sorted(excluded_actions),
            "early_excluded_choices": early_count, "interventions": witnesses, "intervention_witness_limit": 20,
            "retained_choice_points": choice_points}


def validate_case(spec: Spec, size: str | None = None, family: str | None = None, winning_strategies: int | None = None,
                  blocked_slack: int = 0, max_evaluations: int = MAX_EVALUATIONS, timeout: float = 30) -> dict:
    report = {"status": "passed", "errors": [], "states": len(spec.states), "actions": len(spec.actions),
              "requirements": {"size": size, "family": family, "winning_strategies": winning_strategies, "blocked_slack": blocked_slack},
              "limits": {"evaluations": max_evaluations, "graph_nodes": MAX_SITUATIONS, "seconds": timeout}, "early_decisions": EARLY_DECISIONS}
    deadline = monotonic() + timeout

    def check_limits(completed=0, total=0, *, graph_nodes=0):
        if total > max_evaluations:
            raise AnalysisLimit(f"Synthesis needs {total} strategy/scenario evaluations; limit is {max_evaluations}. Simplify the branching.")
        if monotonic() > deadline:
            raise AnalysisLimit(f"Analysis exceeded {timeout:g} seconds.")
        if graph_nodes > MAX_SITUATIONS:
            raise AnalysisLimit(f"Decision graph exceeds {MAX_SITUATIONS} state/fact pairs.")

    try:
        validate_spec_structure(spec)
        predecessors = {state: set() for state in spec.states}
        for action in spec.actions:
            predecessors[action.to_state].add(action.from_state)
        try:
            order = tuple(TopologicalSorter(predecessors).static_order())
        except CycleError as error:
            report["acyclic"] = False
            raise ValueError(f"Workflow contains a cycle: {error.args[1]}") from error
        report["acyclic"] = True
        if size is not None and not ACTION_COUNTS[size][0] <= len(spec.actions) <= ACTION_COUNTS[size][1]:
            report["errors"].append(f"Expected {ACTION_COUNTS[size][0]}–{ACTION_COUNTS[size][1]} actions; got {len(spec.actions)}.")
        report["errors"].extend(scenario_errors(spec))
        actions = _compile_actions(spec)
        scenario_count = len(spec.synthesis.environment_scenarios) or prod(len(action.possible_outcomes)
                                                                         for action in spec.actions if action.possible_outcomes)
        check_limits(total=scenario_count)
        scenarios = _build_environment_scenarios(spec, actions)
        report.update(explore_graph(spec, actions, scenarios, order, check_limits))
        if report["blocked_slack"] < blocked_slack:
            report["errors"].append(f"max_steps must be at least {report['longest_path'] + blocked_slack}, "
                                    f"including {blocked_slack} blocked attempts.")
        evaluations, candidate_count, scenario_count = evaluate_finite_strategies(spec, actions, check_limits,
                                                                               lambda count: check_limits(graph_nodes=count))
        retained, actual_family = retain_finite_strategies(evaluations, scenario_count)
        check_limits()
        winning_count = len(retained) if actual_family == "winning" else 0
        report.update({"family": actual_family, "winning_strategies": winning_count, "retained_strategies": len(retained),
                       "candidate_profiles": candidate_count, "distinct_strategies": len(evaluations), "environment_scenarios": scenario_count,
                       "dominated_strategies": len(evaluations) - len(retained),
                       "retained_success_patterns": len({evaluation.successful_scenarios for evaluation in retained})})
        report.update(intervention_metrics(spec, actions, retained, check_limits))
        report["strategy_diagnostics"] = strategy_diagnostics(spec, actions, scenarios, evaluations, retained, check_limits)
        best_success = report["strategy_diagnostics"]["maximum_successful_scenarios"]
        if not best_success and report["blocked_slack"] >= 0:
            report["errors"].append(goal_conflict(report))
        if family is not None and actual_family != family:
            report["errors"].append(f"Expected family {family}; found {actual_family} with {winning_count} winning strategies. "
                                    f"The best strategy succeeds in {best_success} of {scenario_count} environment scenarios.")
        if winning_strategies is not None and winning_count != winning_strategies:
            report["errors"].append(f"Expected exactly {winning_strategies} winning strategies; found {winning_count}.")
        if actual_family == "winning" and family != "best_effort" and winning_strategies is None and winning_count < 2:
            report["errors"].append(f"Expected at least 2 winning strategies; found {winning_count}.")
        if actual_family == "best_effort" and family != "winning":
            if report["retained_success_patterns"] < 2:
                report["errors"].append("Expected at least 2 incomparable best-effort success patterns.")
            if not report["dominated_strategies"]:
                report["errors"].append("Expected at least one strictly dominated best-effort strategy.")
        if not report["excluded_legal_choices"] and (family is None or family == actual_family):
            report["errors"].append("The strategy guardrail must exclude at least one locally legal choice.")
    except AnalysisLimit as error:
        report["status"] = "inconclusive"
        report["errors"].append(str(error))
    except ValueError as error:
        report["errors"].append(str(error))
    if report["errors"] and report["status"] != "inconclusive":
        report["status"] = "failed"
    return report


def load_case(case_path: Path) -> tuple[Spec, str]:
    spec = Spec.model_validate(yaml.safe_load((case_path / "spec.yaml").read_text(encoding="utf-8")))
    configuration = yaml.safe_load((case_path / "agents.yaml").read_text(encoding="utf-8"))
    agents = configuration["agents"]
    if len(agents) != len(spec.agents) or {agent["id"] for agent in agents} != {agent.id for agent in spec.agents}:
        raise ValueError("Agent configurations must match specification agents exactly.")
    tools_path = case_path / "tools.yaml"
    if tools_path.exists():
        CaseDraft(title=spec.process.id, summary=spec.process.case_request, spec=spec,
                  prompts={agent["id"]: agent["system_prompt"] for agent in agents}, tools=yaml.safe_load(tools_path.read_text(encoding="utf-8")))
        response_check = "declarative responses checked"
    else:
        response_check = "Python response coverage requires execution tests"
    for agent in spec.agents:
        configured_tools = next(configuration for configuration in agents if configuration["id"] == agent.id)["tool_names"]
        if set(configured_tools) != set(agent.available_actions) or len(configured_tools) != len(agent.available_actions):
            raise ValueError(f"Configured tool names do not match actions for {agent.id}.")
        configuration = load_agent_config(str(case_path / "agents.yaml"), agent.id)
        if set(configuration["tool_registry"]) != set(agent.available_actions):
            raise ValueError(f"Tool bindings do not match actions for {agent.id}.")
    return spec, response_check


def save_report(case_path: Path, report: dict) -> None:
    report["checked_at"] = datetime.now(timezone.utc).isoformat()
    (case_path / "validation.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    rows = [("Static validation", report["status"]), ("Acyclic", report.get("acyclic", "—")),
            ("Tool responses", report.get("tool_responses", "—")),
            ("Reachable states / actions", f"{report.get('reachable_states', '—')}/{report.get('states', '—')} / "
                                         f"{report.get('reachable_actions', '—')}/{report.get('actions', '—')}"),
            ("Deadlocks / unsuccessful terminals", f"{len(report['deadlocks']) if 'deadlocks' in report else '—'} / "
                                                   f"{len(report['unsuccessful_terminals']) if 'unsuccessful_terminals' in report else '—'}"),
            ("Longest path / step budget", f"{report.get('longest_path', '—')} / {report.get('step_budget', '—')}"),
            ("Winning / retained strategies", f"{report.get('winning_strategies', '—')} / {report.get('retained_strategies', '—')}"),
            ("Dominated strategies", report.get("dominated_strategies", "—")),
            ("Legal choices excluded / early", f"{report.get('excluded_legal_choices', '—')} / {report.get('early_excluded_choices', '—')}"),
            ("Failures", f"{len(report['errors'])}; see validation.json")]
    readme_path = case_path / "README.md"
    readme = readme_path.read_text(encoding="utf-8") if readme_path.exists() else f"# {case_path.parent.name} / {case_path.name}\n"
    table = "| Check | Result |\n| --- | --- |\n" + "".join(f"| {label} | {value} |\n" for label, value in rows)
    verdict, acceptance, judgment = judgment_status(case_path)
    table += f"| LLM judge | {verdict} |\n"
    if judgment:
        scores = " / ".join(str(assessment.score) for _, assessment in judgment.assessments)
        table += f"| Judge scores (R/C/I/F) | {scores} |\n| Judge findings | {len(judgment.findings)}; see judgment.md |\n"
    elif verdict == "Error":
        table += "| Judge review | Incomplete; see judgment.md |\n"
    table += f"| Acceptance | {acceptance if report['status'] == 'passed' else 'Blocked'} |\n"
    block = f"{REPORT_START}\n{table}{REPORT_END}"
    if REPORT_START in readme:
        readme = re.sub(f"{REPORT_START}.*?{REPORT_END}", lambda match: block, readme, flags=re.DOTALL)
    else:
        readme = re.sub(r"\| Check \| Result \|\n\|[^\n]+\|\n(?:\|[^\n]*\|\n?)+", "", readme)
        readme = readme.rstrip() + "\n\n" + block + "\n"
    readme_path.write_text(readme, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", help="Case folder, such as ../onboarding/medium or onboarding/medium.")
    parser.add_argument("--size", choices=ACTION_COUNTS, help="Enforce generation action-count bounds; legacy size labels are not inferred.")
    parser.add_argument("--family", choices=("winning", "best_effort"))
    parser.add_argument("--winning-strategies", type=int)
    parser.add_argument("--blocked-slack", type=int)
    parser.add_argument("--max-evaluations", type=int, default=MAX_EVALUATIONS)
    parser.add_argument("--timeout", type=float, default=30)
    arguments = parser.parse_args()
    if (arguments.blocked_slack is not None and arguments.blocked_slack < 0) or arguments.max_evaluations < 1 or arguments.timeout <= 0:
        parser.error("Slack must be nonnegative and analysis limits must be positive.")
    if arguments.winning_strategies is not None and arguments.winning_strategies < 0:
        parser.error("--winning-strategies must be nonnegative.")
    case_path = Path(arguments.case)
    if not case_path.is_dir():
        case_path = CASE_DIRECTORY / arguments.case
    if not case_path.is_dir():
        parser.error(f"Case folder does not exist: {case_path}")
    generation_path = case_path / "generation.json"
    try:
        request = json.loads(generation_path.read_text(encoding="utf-8")).get("request", {}) if generation_path.exists() else {}
        spec, response_check = load_case(case_path)
        report = validate_case(spec, arguments.size or request.get("size"), arguments.family or request.get("family"),
                               arguments.winning_strategies if arguments.winning_strategies is not None else request.get("winning_strategies"),
                               arguments.blocked_slack if arguments.blocked_slack is not None else request.get("blocked_slack", 0),
                               arguments.max_evaluations, arguments.timeout)
        report["tool_responses"] = response_check
    except (ValueError, KeyError, OSError, ImportError, SyntaxError, yaml.YAMLError) as error:
        report = {"status": "failed", "errors": [str(error)]}
    save_report(case_path, report)
    print(f"{report['status']}: {case_path / 'validation.json'}")
    for error in report["errors"]:
        print(f"  {error}")
    raise SystemExit(0 if report["status"] == "passed" else 2 if report["status"] == "inconclusive" else 1)


if __name__ == "__main__":
    main()
