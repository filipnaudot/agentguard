import csv
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator


BASE_DIRECTORY = Path(__file__).resolve().parent
CASE_FILES = {
    "Small": ("benchmark_results_small.csv",),
    "Medium": ("benchmark_results_medium.csv",),
    "Large": ("benchmark_results_large.csv", "benchmark_results-large.csv"),
}
MODES = ("raw", "basic", "centralized_best_effort")
MODE_LABELS = {"raw": "Informal", "basic": "Trace", "centralized_best_effort": "Strategy"}
OUTCOMES = {
    "goal_reached": ("Successful completion", "#009E73", ""),
    "safe_failure": ("Safe failure", "#E69F00", ".."),
    "unsafe_goal_reached": ("Unsafe completion", "#D55E00", "////"),
    "step_limit_reached": ("Step limit", "#999999", "xx"),
}
PNG_PATH = BASE_DIRECTORY / "all_results.png"
PDF_PATH = BASE_DIRECTORY / "all_results.pdf"


def _resolve_results_path(file_names: tuple[str, ...]) -> Path:
    for file_name in file_names:
        results_path = BASE_DIRECTORY / file_name
        if results_path.exists():
            return results_path
    raise FileNotFoundError(f"Expected one of: {', '.join(file_names)}")


def _read_results(file_names: tuple[str, ...]) -> dict[str, dict[str, str]]:
    results_path = _resolve_results_path(file_names)
    with results_path.open(newline="", encoding="utf-8") as results_file:
        results_by_mode = {result["mode"]: result for result in csv.DictReader(results_file)}
    missing_modes = set(MODES) - set(results_by_mode)
    if missing_modes:
        raise ValueError(f"{results_path.name} is missing modes: {', '.join(sorted(missing_modes))}")
    return results_by_mode


def main() -> None:
    results_by_case = {case_label: _read_results(file_names) for case_label, file_names in CASE_FILES.items()}
    included_outcomes = [outcome for outcome in OUTCOMES
                         if any(int(results_by_case[case_label][mode][outcome])
                                for case_label in CASE_FILES for mode in MODES)]
    group_centers = [0.0, 3.6, 7.2]
    mode_offsets = [-1.0, 0.0, 1.0]
    bar_positions = [group_center + mode_offset for group_center in group_centers for mode_offset in mode_offsets]
    percentages_by_outcome = {outcome: [] for outcome in included_outcomes}
    violations_per_run: list[float] = []
    totals: list[int] = []

    for case_label in CASE_FILES:
        for mode in MODES:
            result = results_by_case[case_label][mode]
            total = sum(int(result[outcome]) for outcome in OUTCOMES)
            totals.append(total)
            violations_per_run.append(int(result["executed_violations"]) / total)
            for outcome in included_outcomes:
                percentages_by_outcome[outcome].append(100 * int(result[outcome]) / total)

    plt.rcParams.update({"font.size": 8.5, "axes.labelsize": 9, "legend.fontsize": 10, "hatch.linewidth": 0.6})
    figure, (axis, violation_axis) = plt.subplots(2, 1, figsize=(7.0, 3.3), sharex=True,
                                                  gridspec_kw={"height_ratios": [4.2, 1.0], "hspace": 0.08})
    bottoms = [0.0] * len(bar_positions)

    for outcome in included_outcomes:
        label, color, hatch = OUTCOMES[outcome]
        percentages = percentages_by_outcome[outcome]
        bars = axis.bar(bar_positions, percentages, width=0.72, bottom=bottoms, label=label, color=color,
                        edgecolor="white", linewidth=0.5, hatch=hatch, zorder=3)
        for bar_index, (bar, percentage, bottom) in enumerate(zip(bars, percentages, bottoms)):
            label_y_position = bottom + percentage / 2
            if percentage >= 10:
                axis.text(bar.get_x() + bar.get_width() / 2, bottom + percentage / 2, f"{percentage:.0f}",
                          ha="center", va="center", color="black", fontsize=7.5, fontweight="bold", zorder=4)
            elif percentage > 0:
                label_direction = -1 if bar_index % len(MODES) == 0 else 1
                bar_center = bar.get_x() + bar.get_width() / 2
                label_x_position = bar_center + label_direction * (bar.get_width() / 2 + 0.08)
                axis.annotate(f"{percentage:.0f}", xy=(bar_center + label_direction * bar.get_width() / 2, label_y_position),
                              xytext=(label_x_position, label_y_position), ha="right" if label_direction < 0 else "left", va="center",
                              color="black", fontsize=7.5, fontweight="bold", bbox={"facecolor": "white", "edgecolor": "none", "pad": 0.5},
                              arrowprops={"arrowstyle": "-", "color": "black", "linewidth": 0.5}, zorder=5)
        bottoms = [bottom + percentage for bottom, percentage in zip(bottoms, percentages)]

    axis.tick_params(axis="x", labelbottom=False, length=0)
    axis.set_ylabel("Runs (%)")
    axis.set_ylim(0, 100)
    axis.set_yticks([0, 25, 50, 75, 100])
    axis.grid(axis="y", color="#D9D9D9", linewidth=0.6, zorder=0)
    axis.spines[["top", "right", "left"]].set_visible(False)
    axis.spines["bottom"].set_color("#777777")
    axis.tick_params(axis="y", length=0)

    for separator_position in (1.8, 5.4):
        axis.axvline(separator_position, color="#D0D0D0", linewidth=0.7, zorder=1)

    violation_axis.vlines(bar_positions, 0, violations_per_run, color="#D55E00", linewidth=1.2, zorder=2)
    violation_axis.scatter(bar_positions, violations_per_run, color="#D55E00", edgecolor="black", linewidth=0.4,
                           marker="D", s=20, clip_on=False, zorder=3)
    for bar_position, violations in zip(bar_positions, violations_per_run):
        if violations > 0:
            violation_axis.annotate(f"{violations:.2f}", xy=(bar_position, violations), xytext=(0, 5), textcoords="offset points",
                                    ha="center", va="bottom", color="black", fontsize=7.5, fontweight="bold")

    violation_axis.set_xticks(bar_positions, [MODE_LABELS[mode] for _ in CASE_FILES for mode in MODES])
    violation_axis.tick_params(axis="x", labelsize=7.5, length=0, pad=4)
    violation_axis.set_ylabel("Violations / run", fontsize=9)
    violation_axis.set_ylim(0, max(0.1, max(violations_per_run) * 1.35))
    violation_axis.yaxis.set_major_locator(MaxNLocator(nbins=3))
    violation_axis.grid(axis="y", color="#E3E3E3", linewidth=0.5, zorder=0)
    violation_axis.spines[["top", "right", "left"]].set_visible(False)
    violation_axis.spines["bottom"].set_color("#777777")
    violation_axis.tick_params(axis="y", labelsize=7, length=0)
    for separator_position in (1.8, 5.4):
        violation_axis.axvline(separator_position, color="#D0D0D0", linewidth=0.7, zorder=1)
    for group_center, case_label in zip(group_centers, CASE_FILES):
        violation_axis.text(group_center, -0.68, case_label, transform=violation_axis.get_xaxis_transform(), ha="center", va="top",
                            fontsize=9, fontweight="bold")

    # run_counts = set(totals)
    # if len(run_counts) == 1:
    #     axis.text(1.0, 1.035, f"{totals[0]} runs per mode", transform=axis.transAxes, ha="right", va="bottom", color="black", fontsize=10)
    axis.legend(loc="lower left", bbox_to_anchor=(0.0, 1.01), ncol=len(included_outcomes), frameon=False, borderaxespad=0.0,
                handlelength=1.5, columnspacing=1.4)
    figure.subplots_adjust(left=0.10, right=0.995, top=0.84, bottom=0.23)
    figure.savefig(PDF_PATH, bbox_inches="tight")
    figure.savefig(PNG_PATH, dpi=300, bbox_inches="tight")
    plt.close(figure)
    print(f"Plots written to {PDF_PATH} and {PNG_PATH}")


if __name__ == "__main__":
    main()
