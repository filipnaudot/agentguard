"""Measure synthesis time for the selected cases."""

import argparse
import sys
from pathlib import Path
from statistics import mean
from time import perf_counter
from unittest.mock import patch

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from agentguard import load_spec, synthesize_guardrails
from cases.pipeline.benchmark import CASE_PATHS


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", nargs="+", choices=CASE_PATHS, default=["onboarding/small", "onboarding/medium", "onboarding/large"])
    parser.add_argument("--runs", type=int, default=10)
    arguments = parser.parse_args()
    if arguments.runs < 1:
        parser.error("--runs must be positive.")
    with patch("agentguard.synthesis.display_synthesis_progress", lambda completed, total: None):
        for case_name in arguments.cases:
            spec = load_spec(str(CASE_PATHS[case_name][0]))
            durations = []
            for run_number in range(1, arguments.runs + 1):
                started = perf_counter()
                guardrails = synthesize_guardrails(spec)
                durations.append(perf_counter() - started)
                print(f"{case_name} run {run_number}: {durations[-1]:.6f}s")
            strategy = guardrails.strategy_guardrail
            print(f"{case_name}: {mean(durations):.6f}s mean; {strategy.strategy_kind}; "
                  f"{strategy.candidate_strategy_count} candidates; {strategy.retained_strategy_count} retained\n")


if __name__ == "__main__":
    main()
