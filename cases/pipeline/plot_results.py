"""Plot one or more benchmark CSVs with a shared outcome legend."""

import argparse
import csv
from math import ceil
from pathlib import Path

import matplotlib.pyplot as plt


OUTCOMES = {"goal_reached": ("Goal reached", "#009E73"),
            "safe_failure": ("Safe failure", "#E69F00"),
            "unsafe_goal_reached": ("Unsafe goal reached", "#D55E00"),
            "unsafe_failure": ("Unsafe failure", "#CC79A7"),
            "step_limit_reached": ("Step limit", "#999999")}
MODE_LABELS = {"raw": "Informal", "basic": "Trace", "centralized_best_effort": "Strategy", "goal_aware_planner": "Goal-aware planner"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", nargs="+", type=Path, help="Benchmark CSVs; one panel per file.")
    parser.add_argument("--output", type=Path, required=True, help="Output path, such as outcomes.png or outcomes.pdf.")
    arguments = parser.parse_args()
    column_count = min(2, len(arguments.results))
    row_count = ceil(len(arguments.results) / column_count)
    figure, axes = plt.subplots(row_count, column_count, figsize=(5 * column_count, 3 * row_count + 1), squeeze=False)
    for results_path, axis in zip(arguments.results, axes.flat):
        with results_path.open(newline="", encoding="utf-8") as results_file:
            results = list(csv.DictReader(results_file))
        totals = [sum(int(result.get(outcome, 0)) for outcome in OUTCOMES) for result in results]
        lefts = [0.0] * len(results)
        for outcome, (label, color) in OUTCOMES.items():
            percentages = [100 * int(result.get(outcome, 0)) / total for result, total in zip(results, totals)]
            axis.barh([MODE_LABELS[result["mode"]] for result in results], percentages, left=lefts, label=label, color=color)
            lefts = [left + percentage for left, percentage in zip(lefts, percentages)]
        axis.set(title=results_path.stem.removeprefix("benchmark_results_"), xlabel="Runs (%)", xlim=(0, 100))
        axis.invert_yaxis()
        axis.spines[["top", "right"]].set_visible(False)
    for axis in list(axes.flat)[len(arguments.results):]:
        axis.set_visible(False)
    handles, labels = axes.flat[0].get_legend_handles_labels()
    figure.legend(handles, labels, loc="lower center", ncol=3, frameon=False)
    figure.tight_layout(rect=(0, 0.12 / row_count, 1, 1))
    figure.savefig(arguments.output, dpi=200, bbox_inches="tight")
    plt.close(figure)
    print(arguments.output)


if __name__ == "__main__":
    main()
