import csv
from pathlib import Path

import matplotlib.pyplot as plt

BASE_DIRECTORY = Path(__file__).resolve().parent



RESULTS_FILE_SMALL = "benchmark_results_small_claude-haiku-4-5.csv"
RESULTS_FILE_MEDIUM = "benchmark_results_medium_claude-haiku-4-5.csv"
RESULTS_FILE_LARGE = "benchmark_results_large_claude-haiku-4-5.csv"
TITLE = "Claude Haiku 4.5"

# RESULTS_FILE_SMALL = "benchmark_results_small_claude-sonnet-5-5.csv"
# RESULTS_FILE_MEDIUM = "benchmark_results_medium_claude-sonnet-5-5.csv"
# RESULTS_FILE_LARGE = "benchmark_results_large_claude-sonnet-5-5.csv"
# TITLE = "Claude Sonnet 5.5"

# RESULTS_FILE_SMALL = "benchmark_results_small_gpt-5-mini.csv"
# RESULTS_FILE_MEDIUM = "benchmark_results_medium_gpt-5-mini.csv"
# RESULTS_FILE_LARGE = "benchmark_results_large_gpt-5-mini.csv"
# TITLE = "gpt-5-mini"

# RESULTS_FILE_SMALL = "benchmark_results_small_gpt-5-nano.csv"
# RESULTS_FILE_MEDIUM = "benchmark_results_medium_gpt-5-nano.csv"
# RESULTS_FILE_LARGE = "benchmark_results_large_gpt-5-nano.csv"
# TITLE = "gpt-5-nano"


CASE_FILES = {
    "Small": RESULTS_FILE_SMALL,
    "Medium": RESULTS_FILE_MEDIUM,
    "Large": RESULTS_FILE_LARGE,
}
MODES = ("raw", "basic", "centralized_best_effort")
MODE_LABELS = {"raw": "Informal", "basic": "Trace", "centralized_best_effort": "Strategy"}
OUTCOMES = {
    "goal_reached": ("Successful completion", "#009E73"),
    "safe_failure": ("Safe failure", "#E69F00"),
    "unsafe_goal_reached": ("Unsafe completion", "#D55E00"),
    "step_limit_reached": ("Step limit", "#56B4E9"),
}
PNG_PATH = BASE_DIRECTORY / "all_results.png"
PDF_PATH = BASE_DIRECTORY / "all_results.pdf"






def _read_results(file_name: str) -> dict[str, dict[str, str]]:
    results_path = BASE_DIRECTORY / file_name
    with results_path.open(newline="", encoding="utf-8") as results_file:
        results_by_mode = {result["mode"]: result for result in csv.DictReader(results_file)}
    missing_modes = set(MODES) - set(results_by_mode)
    if missing_modes:
        raise ValueError(f"{results_path.name} is missing modes: {', '.join(sorted(missing_modes))}")
    return results_by_mode


def main() -> None:
    results_by_case = {case_label: _read_results(file_name) for case_label, file_name in CASE_FILES.items()}
    included_outcomes = [outcome for outcome in OUTCOMES
                         if any(int(results_by_case[case_label][mode][outcome])
                                for case_label in CASE_FILES for mode in MODES)]
    legend_column_count = min(2, len(included_outcomes))
    legend_row_count = (len(included_outcomes) + legend_column_count - 1) // legend_column_count
    bar_positions = [8.0, 7.0, 6.0, 4.0, 3.0, 2.0, 0.0, -1.0, -2.0]
    case_label_positions = [8.8, 4.8, 0.8]
    percentages_by_outcome = {outcome: [] for outcome in included_outcomes}

    for case_label in CASE_FILES:
        for mode in MODES:
            result = results_by_case[case_label][mode]
            total = sum(int(result[outcome]) for outcome in OUTCOMES)
            for outcome in included_outcomes:
                percentages_by_outcome[outcome].append(100 * int(result[outcome]) / total)

    plt.rcParams.update({"font.size": 8, "axes.labelsize": 8, "legend.fontsize": 7.5})
    figure, axis = plt.subplots(figsize=(3.35, 3.5))
    lefts = [0.0] * len(bar_positions)

    for outcome in included_outcomes:
        label, color = OUTCOMES[outcome]
        percentages = percentages_by_outcome[outcome]
        bars = axis.barh(bar_positions, percentages, height=0.68, left=lefts, label=label, color=color,
                         edgecolor="white", linewidth=0.5, zorder=3)
        for bar, percentage, left in zip(bars, percentages, lefts):
            if percentage >= 5:
                axis.text(left + percentage / 2, bar.get_y() + bar.get_height() / 2, f"{percentage:.0f}",
                          ha="center", va="center", color="black", fontsize=7.5, fontweight="bold", zorder=4)
            elif percentage > 0:
                axis.annotate(f"{percentage:.0f}", xy=(left + percentage, bar.get_y() + bar.get_height() / 2), xytext=(3, 0),
                              textcoords="offset points", ha="left", va="center", color="black", fontsize=7.5, fontweight="bold",
                              bbox={"facecolor": "white", "edgecolor": "none", "pad": 0.3}, clip_on=False, zorder=5)
        lefts = [left + percentage for left, percentage in zip(lefts, percentages)]

    axis.set_yticks(bar_positions, [MODE_LABELS[mode] for _ in CASE_FILES for mode in MODES])
    axis.tick_params(axis="y", labelsize=8, length=0, pad=4)
    axis.set_xlabel("Runs (%)")
    axis.set_xlim(0, 100)
    axis.set_ylim(-2.6, 9.35)
    axis.set_xticks([0, 50, 100])
    axis.grid(axis="x", color="#D9D9D9", linewidth=0.6, zorder=0)
    axis.spines[["top", "right", "left"]].set_visible(False)
    axis.spines["bottom"].set_color("#777777")
    axis.tick_params(axis="x", length=0)

    for case_label, case_label_position in zip(CASE_FILES, case_label_positions):
        axis.text(0, case_label_position, case_label, ha="left", va="center", fontsize=8.5, fontweight="bold")

    handles, labels = axis.get_legend_handles_labels()
    figure.legend(handles, labels, loc="upper left", bbox_to_anchor=(0.03, 0.91), ncol=legend_column_count, frameon=False,
                  borderaxespad=0.0, handlelength=1.0, handletextpad=0.4, columnspacing=0.8)
    figure.suptitle(TITLE, x=0.5, y=0.97, fontsize=9, fontweight="bold")
    figure.subplots_adjust(left=0.25, right=0.96, top=0.82 - 0.06 * (legend_row_count - 1), bottom=0.10)
    figure.savefig(PDF_PATH)
    figure.savefig(PNG_PATH, dpi=300)
    plt.close(figure)
    print(f"Plots written to {PDF_PATH} and {PNG_PATH}")


if __name__ == "__main__":
    main()
