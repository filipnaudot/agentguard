"""Persist authoring attempts independently of case acceptance."""

import json
from datetime import datetime, timezone


def write_json(path, value) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def start_run(case_directory, arguments, messages):
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    directory = case_directory / "pipeline" / "runs" / f"{arguments.name}_{arguments.size}_{timestamp}"
    directory.mkdir(parents=True)
    write_json(directory / "request.json", {"request": vars(arguments), "messages": messages})
    print(f"Run log: {directory}")
    return directory


def repair_feedback(error, analysis=None, judgment=None) -> str:
    details = {"errors": [str(error)]}
    if analysis and analysis["status"] != "passed":
        details = {key: analysis[key] for key in ["errors", "family", "winning_strategies", "goal_diagnostics", "strategy_diagnostics",
                                                 "retained_choice_points"] if key in analysis}
    if judgment and judgment.get("judgment"):
        details["judge"] = judgment["judgment"]
    return ("Repair the previous draft. Preserve its scenario, agent roles, and unaffected parts. "
            "Fix the cause of each failure, changing states, actions, outcomes, or goals where the structure is at fault. "
            "Do not weaken the business objective or safety requirements, or satisfy a check by relabeling or trivializing the model.\n"
            + json.dumps(details, ensure_ascii=False) + "\nReturn the complete corrected case as JSON, not a patch.")
