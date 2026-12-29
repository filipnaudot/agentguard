"""Run the semantic judge on an existing case without changing its specification."""

import argparse
import inspect
import json
import sys
from pathlib import Path

import yaml
from dotenv import load_dotenv

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from cases.pipeline.case_config import load_agent_config
from cases.pipeline.judge import ACCEPTANCE, DEFAULT_JUDGE_MODEL, JudgeError, judge_case, save_judgment
from cases.pipeline.validate import CASE_DIRECTORY, load_case, save_report, validate_case


def load_review_input(case_path: Path, spec) -> tuple[dict, tuple[Path, ...]]:
    agents = yaml.safe_load((case_path / "agents.yaml").read_text(encoding="utf-8"))["agents"]
    case = {"spec": spec.model_dump(by_alias=True, mode="json"), "prompts": {agent["id"]: agent["system_prompt"] for agent in agents}}
    tools_path = case_path / "tools.yaml"
    if tools_path.exists():
        case["tools"] = yaml.safe_load(tools_path.read_text(encoding="utf-8"))
        return case, ()
    tools = {name: tool for agent in spec.agents
             for name, tool in load_agent_config(str(case_path / "agents.yaml"), agent.id)["tool_registry"].items()}
    sources = {Path(inspect.getsourcefile(tool)) for tool in tools.values()}
    sources.add(Path(__file__).with_name("case_store.py"))
    case["tools"] = {name: {"description": tool.__doc__ or ""} for name, tool in tools.items()}
    case["python_sources"] = {str(path.relative_to(CASE_DIRECTORY)): path.read_text(encoding="utf-8") for path in sorted(sources)}
    return case, tuple(sorted(sources))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", help="Case folder, such as ../onboarding/medium.")
    parser.add_argument("--model", default=DEFAULT_JUDGE_MODEL)
    arguments = parser.parse_args()
    case_path = Path(arguments.case)
    if not case_path.is_dir():
        case_path = CASE_DIRECTORY / arguments.case
    if not (case_path / "validation.json").exists():
        parser.error("Run validate.py on this case first.")
    load_dotenv()
    try:
        previous = json.loads((case_path / "validation.json").read_text(encoding="utf-8"))
        spec, response_check = load_case(case_path)
        analysis = validate_case(spec, **previous["requirements"], max_evaluations=previous["limits"]["evaluations"],
                                 timeout=previous["limits"]["seconds"])
        analysis["tool_responses"] = response_check
        save_report(case_path, analysis)
        if analysis["status"] != "passed":
            parser.exit(1, "Static validation did not pass; no judge call was made.\n")
        case, sources = load_review_input(case_path, spec)
        record = judge_case(case, analysis, arguments.model)
        save_judgment(case_path, record, sources)
        save_report(case_path, analysis)
    except (JudgeError, ValueError, OSError, KeyError) as error:
        parser.exit(1, f"Review failed: {error}\nNo new judgment was accepted.\n")
    if record.get("status") == "error":
        parser.exit(2, f"Judge review incomplete; case preserved for human review: {case_path / 'judgment.md'}\n")
    verdict = record["judgment"]["verdict"]
    print(f"{ACCEPTANCE[verdict]}: {case_path / 'judgment.json'}")
    raise SystemExit({"pass": 0, "flag": 2, "repair": 1}[verdict])


if __name__ == "__main__":
    main()
