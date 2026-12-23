"""Persist judge audits and render short human-readable reviews."""

import json
from hashlib import sha256
from os.path import relpath
from pathlib import Path

from cases.pipeline.judge_schema import Judgment


ACCEPTANCE = {"pass": "Accepted", "flag": "Needs review", "repair": "Repair required"}


def render_judgment(record: dict) -> str:
    judgment = record.get("judgment")
    text = "# Judge review\n\n"
    if judgment is None:
        text += "**Needs human review: judge output could not be validated.**\n\n"
        text += record.get("error", "No valid judge response.").splitlines()[0] + "\n\n"
        judgment = next((attempt["judgment"] for attempt in reversed(record.get("attempts", [])) if attempt.get("judgment")), None)
        if judgment:
            text += "The following scores and findings are **unverified**.\n\n"
    else:
        text += f"**{ACCEPTANCE[judgment['verdict']]}**\n\n"
    text += f"Model: `{record['model']}`. Full audit and usage: `judgment.json`.\n"
    if not judgment:
        return text
    text += "\n| Criterion | Score | Motivation |\n| --- | ---: | --- |\n"
    for criterion, assessment in judgment["assessments"].items():
        motivation = assessment["motivation"].replace("|", "\\|").replace("\n", " ")
        text += f"| {criterion.replace('_', ' ')} | {assessment['score']} | {motivation} |\n"
    for index, finding in enumerate(judgment["findings"], 1):
        location = finding["location"].removeprefix("/case/").replace("~1", "/").replace("~0", "~")
        text += f"\n{index}. **{finding['severity'].title()} — {location}**\n\n{finding['motivation']}\n\n"
        text += f"Evidence: {finding['evidence']}\n\n"
        label = "Human decision" if finding["severity"] == "flag" else "Required correction"
        text += f"{label}: {finding['resolution']}\n"
    if not judgment["findings"]:
        text += "\nNo material issues found.\n"
    return text


def save_judgment(case_path: Path, record: dict, extra_sources: tuple[Path, ...] = ()) -> None:
    record = dict(record)
    sources = [case_path / "spec.yaml", case_path / "agents.yaml", case_path / "tools.yaml",
               Path(__file__).with_name("judge_prompt.md"), Path(__file__).with_name("judge_schema.py"), *extra_sources]
    record["sources"] = {relpath(path, case_path): sha256(path.read_bytes()).hexdigest() if path.exists() else None for path in sources}
    (case_path / "judgment.json").write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (case_path / "judgment.md").write_text(render_judgment(record), encoding="utf-8")


def judgment_status(case_path: Path) -> tuple[str, str, Judgment | None]:
    path = case_path / "judgment.json"
    if not path.exists():
        return "Pending", "Draft", None
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
        if not record["sources"]:
            return "Invalid report", "Draft", None
        for name, digest in record["sources"].items():
            source = case_path / name
            current_digest = sha256(source.read_bytes()).hexdigest() if source.exists() else None
            if current_digest != digest:
                return "Stale", "Draft", None
        if record.get("status") == "error":
            return "Error", "Needs review", None
        judgment = Judgment.model_validate(record["judgment"])
        analysis = json.loads((case_path / "validation.json").read_text(encoding="utf-8"))
        acceptance = ACCEPTANCE[judgment.verdict] if analysis["status"] == "passed" else "Blocked"
    except (OSError, KeyError, TypeError, ValueError):
        return "Invalid report", "Draft", None
    return judgment.verdict, acceptance, judgment
