import csv
from pathlib import Path

import matplotlib.pyplot as plt


RESULTS_PATH = Path("benchmark_results.csv")
PLOT_PATH = Path("benchmark_results.png")
OUTCOMES = {"goal_reached": ("Goal reached", "#009E73"),
            "safe_failure": ("Safe failure", "#E69F00"),
            "unsafe_goal_reached": ("Unsafe goal reached", "#D55E00"),
            "step_limit_reached": ("Step limit reached", "#999999")}
MODE_LABELS = {"raw": "Informal", "basic": "Trace", "centralized_best_effort": "Strategy"}


with RESULTS_PATH.open(newline="", encoding="utf-8") as results_file:
    results = list(csv.DictReader(results_file))

totals = [sum(int(result[outcome]) for outcome in OUTCOMES) for result in results]
bottoms = [0.0] * len(results)
figure, axis = plt.subplots(figsize=(8, 5))

for outcome, (label, color) in OUTCOMES.items():
    percentages = [100 * int(result[outcome]) / total for result, total in zip(results, totals)]
    axis.bar([MODE_LABELS[result["mode"]] for result in results], percentages, bottom=bottoms, label=label, color=color)
    bottoms = [bottom + percentage for bottom, percentage in zip(bottoms, percentages)]

axis.set(title="Vendor onboarding outcomes", ylabel="Runs (%)", ylim=(0, 100))
axis.legend(loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=2, frameon=False)
figure.tight_layout()
figure.savefig(PLOT_PATH, dpi=200, bbox_inches="tight")
print(f"Plot written to {PLOT_PATH}")
