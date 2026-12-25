"""Commit each planner run to one reproducibly sampled winning strategy."""

from dataclasses import replace
from random import Random

from agentguard.finite_synthesis import _compile_guardrail
from agentguard.guardrails import GuardrailSet


def plan_selections(guardrails: GuardrailSet, case_name: str, runs: int) -> dict:
    strategy = guardrails.strategy_guardrail
    winning_count = len(strategy.retained_strategies) if strategy is not None and strategy.strategy_kind == "winning" else 0
    seeds = [f"{case_name}:{index}" for index in range(runs)]
    return {"winning_strategy_count": winning_count,
            "selections": [{"seed": seed, "strategy_index": Random(seed).randrange(winning_count)} for seed in seeds] if winning_count else []}


def select_strategy(guardrails: GuardrailSet, strategy_index: int) -> GuardrailSet:
    strategy = guardrails.strategy_guardrail
    if strategy is None or strategy.strategy_kind != "winning":
        raise ValueError("The goal-aware planner requires a winning strategy.")
    selected = _compile_guardrail((strategy.retained_strategies[strategy_index],), strategy_kind="winning",
                                  candidate_strategy_count=strategy.candidate_strategy_count,
                                  environment_scenario_count=strategy.environment_scenario_count)
    return replace(guardrails, strategy_guardrail=selected)
