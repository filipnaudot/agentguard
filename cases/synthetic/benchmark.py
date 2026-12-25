"""Benchmark generated processes with raw, basic and strategy-level monitoring."""

from __future__ import annotations

import argparse
import random
import sys
from dataclasses import dataclass
from pathlib import Path
from statistics import fmean
from time import perf_counter
from typing import cast

from rich import box
from rich.console import Console
from rich.table import Table

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from agentguard import synthesize_guardrails
from agentguard.config import Spec
from agentguard.guardrails import GuardrailSet
from agentguard.runtime import TraceMonitor

from cases.synthetic.generator import GeneratedProcess, ProcessFamily, generate_process


MODES = ("raw", "basic", "strategy")


@dataclass(frozen=True)
class PreparedProcess:
    """A generated process and its two compiled guardrail forms."""
    generated_process: GeneratedProcess
    basic_spec: Spec
    basic_guardrails: GuardrailSet
    strategy_guardrails: GuardrailSet
    synthesis_seconds: float


@dataclass(frozen=True)
class RunResult:
    """The observable result of one controller run."""
    goal_reached: bool
    terminal_failure: bool
    incomplete: bool
    blocked_calls: int
    tool_calls: int
    accepted_local_errors: int
    accepted_strategic_errors: int
    strategy_decisions: int
    multiple_choice_decisions: int


def prepare_process(generated_process: GeneratedProcess) -> PreparedProcess:
    """Compile basic checks and synthesize the strategy guardrail once."""
    basic_spec = generated_process.spec.model_copy(
        update={"synthesis": generated_process.spec.synthesis.model_copy(update={"mode": "basic"})})
    basic_guardrails = synthesize_guardrails(basic_spec)
    synthesis_started = perf_counter()
    strategy_guardrails = synthesize_guardrails(generated_process.spec)
    synthesis_seconds = perf_counter() - synthesis_started
    strategy_guardrail = strategy_guardrails.strategy_guardrail
    if strategy_guardrail is None:
        raise RuntimeError("strategy synthesis did not return a strategy guardrail")

    expected_kind = "winning" if generated_process.family == "winning" else "best_effort"
    observed_structure = (strategy_guardrail.strategy_kind,
                          strategy_guardrail.candidate_strategy_count,
                          strategy_guardrail.retained_strategy_count)
    expected_structure = (expected_kind,
                          generated_process.expected_candidate_strategy_count,
                          generated_process.expected_retained_strategy_count)
    if observed_structure != expected_structure:
        raise RuntimeError(f"generated structure was not preserved: expected={expected_structure}, observed={observed_structure}")
    return PreparedProcess(generated_process=generated_process,
                           basic_spec=basic_spec,
                           basic_guardrails=basic_guardrails,
                           strategy_guardrails=strategy_guardrails,
                           synthesis_seconds=synthesis_seconds)


def _proposal_order(generated_process: GeneratedProcess,
                    state_name: str,
                    run_seed: int,
                    local_error_rate: float,
                    strategic_error_rate: float) -> tuple[str, ...]:
    """Create a reproducible action preference order for one decision."""
    stage_index = int(state_name.rsplit("_", maxsplit=1)[1])
    random_generator = random.Random(run_seed * 1_000_003 + stage_index * 10_007)
    current_actions = list(generated_process.action_ids_by_state[state_name])
    proposals: list[str] = []

    future_dead_end_actions = sorted(action_id
                                     for action_id in generated_process.dead_end_action_ids
                                     if generated_process.action_stage[action_id] > stage_index)
    if future_dead_end_actions and random_generator.random() < local_error_rate:
        proposals.append(random_generator.choice(future_dead_end_actions))

    preferred_action = generated_process.preferred_action_by_state.get(state_name)
    inferior_actions = list(generated_process.inferior_action_ids_by_state[state_name])
    if preferred_action is None:
        random_generator.shuffle(current_actions)
        proposals.extend(current_actions)
    elif inferior_actions and random_generator.random() < strategic_error_rate:
        random_generator.shuffle(inferior_actions)
        proposals.extend(inferior_actions)
        proposals.append(preferred_action)
    else:
        proposals.append(preferred_action)
        remaining_actions = [action_id for action_id in current_actions if action_id != preferred_action]
        random_generator.shuffle(remaining_actions)
        proposals.extend(remaining_actions)
    return tuple(dict.fromkeys(proposals))


def _permitted_strategy_action_count(monitor: TraceMonitor, agent_id: str) -> int:
    """Count strategy actions that can extend the monitor's current history."""
    strategy_guardrail = monitor.guardrails.strategy_guardrail
    if strategy_guardrail is None or monitor.current_guardrail_state is None:
        return 0
    permitted_actions = {transition.event.action_id
                         for transition in strategy_guardrail.transitions
                         if transition.source_state == monitor.current_guardrail_state
                         and transition.event.agent_id == agent_id
                         and transition.event.process_state == monitor.current_state
                         and transition.event.fact_valuation == monitor.current_facts}
    return len(permitted_actions)


def run_controller(prepared_process: PreparedProcess,
                   mode: str,
                   run_seed: int,
                   local_error_rate: float,
                   strategic_error_rate: float) -> RunResult:
    """Run one seeded stochastic controller under the selected monitoring mode."""
    generated_process = prepared_process.generated_process
    if mode == "strategy":
        spec = generated_process.spec
        guardrails = prepared_process.strategy_guardrails
    else:
        spec = prepared_process.basic_spec
        guardrails = prepared_process.basic_guardrails
    monitor = TraceMonitor(spec, guardrails)
    scenario_index = random.Random(run_seed + 97).randrange(len(generated_process.environment_outcomes))
    blocked_calls = 0
    tool_calls = 0
    accepted_local_errors = 0
    accepted_strategic_errors = 0
    strategy_decisions = 0
    multiple_choice_decisions = 0
    maximum_tool_calls = generated_process.stage_count * (generated_process.choice_count + 1)

    while monitor.current_state.name != generated_process.terminal_state and tool_calls < maximum_tool_calls:
        state_name = monitor.current_state.name
        if not monitor.current_facts.to_dict().get("viable", False):
            break
        agent_id = generated_process.agent_by_state[state_name]
        current_actions = generated_process.action_ids_by_state[state_name]
        if mode == "strategy":
            permitted_action_count = _permitted_strategy_action_count(monitor, agent_id)
            strategy_decisions += 1
            multiple_choice_decisions += permitted_action_count > 1
        proposals = _proposal_order(generated_process, state_name, run_seed, local_error_rate, strategic_error_rate)
        action_accepted = False
        for action_id in proposals:
            if mode == "raw":
                result = monitor.process_unchecked({"agent": agent_id, "action": action_id})
            else:
                result = monitor.process({"agent": agent_id, "action": action_id})
            tool_calls += 1
            if not result.allowed:
                blocked_calls += 1
                continue

            accepted_local_errors += action_id not in current_actions
            accepted_strategic_errors += action_id in generated_process.inferior_action_ids_by_state[state_name]
            observed_outcome = generated_process.environment_outcomes[scenario_index].get(action_id)
            if observed_outcome is not None:
                monitor.observe(observed_outcome)
            action_accepted = True
            break
        if not action_accepted:
            break

    goal_reached = all(monitor.goals_reached(agent_id) for agent_id in generated_process.agent_ids)
    terminated = monitor.current_state.name == generated_process.terminal_state
    return RunResult(goal_reached=goal_reached,
                     terminal_failure=terminated and not goal_reached,
                     incomplete=not terminated,
                     blocked_calls=blocked_calls,
                     tool_calls=tool_calls,
                     accepted_local_errors=accepted_local_errors,
                     accepted_strategic_errors=accepted_strategic_errors,
                     strategy_decisions=strategy_decisions,
                     multiple_choice_decisions=multiple_choice_decisions)


def _percentage(count: int, total: int) -> str:
    return f"{100 * count / total:.1f}%"


def _print_model_table(console: Console, prepared_processes: list[PreparedProcess]) -> None:
    table = Table(title="Generated model and synthesis results", box=box.SIMPLE_HEAVY)
    table.add_column("Family", no_wrap=True)
    for heading in ("Size", "St.", "Act.", "Cand.", "Env.", "Retained", "Aut.", "Time (s)"):
        table.add_column(heading, justify="right")
    for prepared_process in prepared_processes:
        generated_process = prepared_process.generated_process
        strategy_guardrail = prepared_process.strategy_guardrails.strategy_guardrail
        if strategy_guardrail is None:
            raise RuntimeError("missing strategy guardrail")
        table.add_row(generated_process.family,
                      str(generated_process.stage_count),
                      str(len(generated_process.spec.states)),
                      str(len(generated_process.spec.actions)),
                      f"{strategy_guardrail.candidate_strategy_count:,}",
                      str(strategy_guardrail.environment_scenario_count),
                      f"{strategy_guardrail.retained_strategy_count:,}",
                      str(strategy_guardrail.state_count),
                      f"{prepared_process.synthesis_seconds:.3f}")
    console.print(table)


def _print_behavior_tables(console: Console,
                           prepared_processes: list[PreparedProcess],
                           results: dict[tuple[str, int, str], list[RunResult]]) -> None:
    outcome_table = Table(title="Controller outcomes", box=box.SIMPLE_HEAVY)
    intervention_table = Table(title="Controller interventions and retained choice", box=box.SIMPLE_HEAVY)
    for table in (outcome_table, intervention_table):
        table.add_column("Family", no_wrap=True)
        table.add_column("Size", justify="right")
        table.add_column("Mode", no_wrap=True)
    for heading in ("Goal", "Terminal fail", "Incomplete", "Calls/run"):
        outcome_table.add_column(heading, justify="right")
    for heading in ("Blocked/run", "Bad accepted/run", "Multi-choice"):
        intervention_table.add_column(heading, justify="right")
    for prepared_process in prepared_processes:
        generated_process = prepared_process.generated_process
        for mode in MODES:
            runs = results[(generated_process.family, generated_process.stage_count, mode)]
            strategy_decisions = sum(run.strategy_decisions for run in runs)
            multiple_choice_decisions = sum(run.multiple_choice_decisions for run in runs)
            multi_choice = "-" if not strategy_decisions else _percentage(multiple_choice_decisions, strategy_decisions)
            shared_columns = (generated_process.family, str(generated_process.stage_count), mode)
            outcome_table.add_row(*shared_columns,
                                  _percentage(sum(run.goal_reached for run in runs), len(runs)),
                                  _percentage(sum(run.terminal_failure for run in runs), len(runs)),
                                  _percentage(sum(run.incomplete for run in runs), len(runs)),
                                  f"{fmean(run.tool_calls for run in runs):.2f}")
            intervention_table.add_row(*shared_columns,
                                       f"{fmean(run.blocked_calls for run in runs):.2f}",
                                       f"{fmean(run.accepted_local_errors + run.accepted_strategic_errors for run in runs):.2f}",
                                       multi_choice)
    console.print(outcome_table)
    console.print(intervention_table)


def main() -> None:
    argument_parser = argparse.ArgumentParser(description="Run the generated finite-process benchmark.")
    argument_parser.add_argument("--sizes", nargs="+", type=int, default=[5, 8, 11], help="Numbers of sequential decision stages.")
    argument_parser.add_argument("--agents", type=int, default=3)
    argument_parser.add_argument("--choices", type=int, default=2, help="Actions available at each viable decision.")
    argument_parser.add_argument("--scenarios", type=int, default=4)
    argument_parser.add_argument("--runs", type=int, default=200)
    argument_parser.add_argument("--seed", type=int, default=7)
    argument_parser.add_argument("--local-error-rate", type=float, default=0.10)
    argument_parser.add_argument("--strategic-error-rate", type=float, default=0.25)
    argument_parser.add_argument("--free-stage-fraction", type=float, default=0.30)
    argument_parser.add_argument("--families", nargs="+", choices=("winning", "best_effort"), default=["winning", "best_effort"])
    arguments = argument_parser.parse_args()
    if arguments.runs < 1:
        raise ValueError("--runs must be at least 1")
    if not 0 <= arguments.local_error_rate <= 1 or not 0 <= arguments.strategic_error_rate <= 1:
        raise ValueError("error rates must be between 0 and 1")

    prepared_processes: list[PreparedProcess] = []
    results: dict[tuple[str, int, str], list[RunResult]] = {}
    for family_index, family_name in enumerate(arguments.families):
        family = cast(ProcessFamily, family_name)
        for stage_count in arguments.sizes:
            model_seed = arguments.seed + family_index * 1_000_000 + stage_count * 10_000
            generated_process = generate_process(stage_count=stage_count,
                                                 agent_count=arguments.agents,
                                                 choice_count=arguments.choices,
                                                 scenario_count=arguments.scenarios,
                                                 family=family,
                                                 seed=model_seed,
                                                 free_stage_fraction=arguments.free_stage_fraction)
            prepared_process = prepare_process(generated_process)
            prepared_processes.append(prepared_process)
            for mode in MODES:
                results[(family, stage_count, mode)] = [run_controller(prepared_process,
                                                                       mode,
                                                                       run_seed=arguments.seed + run_index,
                                                                       local_error_rate=arguments.local_error_rate,
                                                                       strategic_error_rate=arguments.strategic_error_rate)
                                                        for run_index in range(arguments.runs)]

    console = Console()
    console.print(f"Agents: {arguments.agents}. Size is the number of decisions; actions = size × {arguments.choices}; "
                  f"candidates = {arguments.choices}^size.")
    _print_model_table(console, prepared_processes)
    _print_behavior_tables(console, prepared_processes, results)


if __name__ == "__main__":
    main()
