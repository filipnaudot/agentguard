"""Generate inspectable case drafts without generating executable code."""

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml
from dotenv import load_dotenv
from litellm import completion, get_model_info
from openai import OpenAIError

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from cases.pipeline.case_config import CaseDraft
from cases.pipeline.generation_log import repair_feedback, start_run, write_json
from cases.pipeline.judge import DEFAULT_JUDGE_MODEL, judge_case, save_judgment
from cases.pipeline.validate import ACTION_COUNTS, MAX_EVALUATIONS, save_report, validate_case


CASE_DIRECTORY = Path(__file__).resolve().parents[1]
MAX_ATTEMPTS = 15


def build_messages(brief: str, size: str, family: str, winning_strategies: int | None = None, blocked_slack: int = 0) -> list[dict[str, str]]:
    minimum_actions, maximum_actions = ACTION_COUNTS[size]
    instructions = Path(__file__).with_name("generation_prompt.md").read_text(encoding="utf-8")
    request = {"brief": brief, "family": family, "size": size, "action_count": [minimum_actions, maximum_actions],
               "winning_strategies": winning_strategies, "blocked_slack": blocked_slack, "schema": CaseDraft.model_json_schema()}
    return [{"role": "system", "content": instructions}, {"role": "user", "content": json.dumps(request, indent=2)}]


def author_case(arguments: argparse.Namespace) -> tuple[CaseDraft, dict]:
    messages = build_messages(arguments.brief, arguments.size, arguments.family, arguments.winning_strategies, arguments.blocked_slack)
    run_directory = start_run(CASE_DIRECTORY, arguments, messages)
    attempts, latest_valid = [], None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        print(f"Authoring attempt {attempt}/{MAX_ATTEMPTS}.")
        attempt_data, analysis, judging, raw_response = {}, None, None, None
        attempts.append(attempt_data)
        attempt_path = run_directory / f"attempt_{attempt:02d}.json"
        try:
            response = completion(model=arguments.model, messages=messages, response_format={"type": "json_object"},
                                  max_tokens=arguments.max_tokens, reasoning_effort="high")
            raw_response = response.choices[0].message.content
            attempt_data["response"] = response.model_dump(mode="json")
            write_json(attempt_path, attempt_data)
            if response.choices[0].finish_reason != "stop" or not raw_response:
                raise ValueError("Generation did not finish normally. Return a complete, concise JSON object.")
            draft = CaseDraft.model_validate_json(raw_response)
            analysis = validate_case(draft.spec, arguments.size, arguments.family, arguments.winning_strategies,
                                     arguments.blocked_slack, arguments.max_evaluations, arguments.timeout)
            attempt_data["analysis"] = analysis
            if analysis["status"] != "passed":
                raise ValueError("; ".join(analysis["errors"]))
            record = {"created_at": datetime.now(timezone.utc).isoformat(), "request": vars(arguments), "messages": messages,
                      "response": attempt_data["response"], "attempts": attempts, "analysis": analysis, "status": "awaiting_judge",
                      "run_directory": str(run_directory)}
            latest_valid = run_directory / f"valid_{attempt:02d}"
            attempt_data["checkpoint"] = str(latest_valid)
            write_case(latest_valid, draft, arguments.agent_model or arguments.model, record)
            print(f"Static validation passed. Draft saved: {latest_valid}")
            judging = judge_case(draft.model_dump(by_alias=True, mode="json"), analysis, arguments.judge_model)
            attempt_data["judge"] = judging
            verdict = judging["judgment"]["verdict"] if judging.get("judgment") else None
            status = "accepted" if verdict == "pass" else "repair_required" if verdict == "repair" else "needs_review"
            record.update(judge=judging, status=status)
            save_judgment(latest_valid, judging)
            save_report(latest_valid, analysis)
            write_json(latest_valid / "generation.json", record)
            if verdict == "repair":
                raise ValueError("Semantic review requests repair.")
            return draft, record
        except ValueError as error:
            attempt_data["error"] = str(error)
            if "response" not in attempt_data:
                raise RuntimeError(f"Authoring request failed. Saved work: {run_directory}. {error}") from error
            print(f"Validation failed: {error}")
            feedback = repair_feedback(error, analysis, judging)
            attempt_data["feedback"] = feedback
            messages = messages[:2] + [{"role": "assistant", "content": raw_response or "No output."}, {"role": "user", "content": feedback}]
        except OpenAIError as error:
            attempt_data["error"] = str(error)
            raise RuntimeError(f"Authoring request failed. Saved work: {run_directory}. {error}") from error
        finally:
            write_json(attempt_path, attempt_data)
    raise RuntimeError(f"The model could not produce an accepted case after {MAX_ATTEMPTS} attempts. "
                       f"Run log: {run_directory}. Latest statically valid draft: {latest_valid or 'none'}.")


def write_case(destination: Path, draft: CaseDraft, agent_model: str, record: dict) -> None:
    case_identifier = f"{destination.parent.name}/{destination.name}"
    agents = {"defaults": {"model": agent_model, "max_completion_tokens": 10000, "tool_choice": "auto", "parallel_tool_calls": False},
              "agents": [{"id": agent.id, "system_prompt": draft.prompts[agent.id], "tool_names": agent.available_actions}
                         for agent in draft.spec.agents]}
    documents = {"spec.yaml": draft.spec.model_dump(by_alias=True, mode="json", exclude_defaults=True), "agents.yaml": agents,
                 "tools.yaml": {name: tool.model_dump(mode="json", exclude_defaults=True) for name, tool in draft.tools.items()}}
    files = {name: yaml.safe_dump(document, sort_keys=False, allow_unicode=True, width=150) for name, document in documents.items()}
    files["generation.json"] = json.dumps(record, indent=2, ensure_ascii=False) + "\n"
    analysis = record.get("analysis")
    files["README.md"] = (f"# {draft.title}\n\n{draft.summary}\n\nRun from the repository root:\n\n```bash\n"
                          f"python -m cases.pipeline.benchmark --cases {case_identifier} --runs 20\n"
                          f"python -m cases.pipeline.render_guardrail_html cases/{case_identifier}/spec.yaml "
                          f"cases/{case_identifier}/graph.html\n```\n\n"
                          "| Check | Result |\n| --- | --- |\n| Format and bindings | Passed |\n"
                          "| Strategy analysis | Pending |\n| LLM judge | Pending |\n| Acceptance | Draft |\n")
    if record.get("status") == "awaiting_judge":
        files["README.md"] = f"# {draft.title}\n\n{draft.summary}\n\nSaved generation attempt; this checkpoint is not a published benchmark case.\n"
    destination.mkdir(parents=True)
    for name, content in files.items():
        (destination / name).write_text(content, encoding="utf-8")
    if record.get("judge"):
        save_judgment(destination, record["judge"])
    if analysis:
        analysis["tool_responses"] = "declarative responses checked"
        save_report(destination, analysis)


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate a case, check its strategy count, and repair failed drafts up to 15 attempts.")
    parser.add_argument("--name", required=True, help="Task folder under cases/, using lowercase letters, numbers, and underscores.")
    parser.add_argument("--brief", required=True, help="Domain, task, constraints, and desired sources of difficulty.")
    parser.add_argument("--size", choices=ACTION_COUNTS, default="small", help="Target action count; see cases/README.md.")
    parser.add_argument("--family", choices=("winning", "best_effort"), default="winning")
    parser.add_argument("--winning-strategies", type=int, help="Exact winning-strategy count; otherwise at least two for winning cases.")
    parser.add_argument("--model", required=True, help="Authoring model, using the same provider/model syntax as autom8.")
    parser.add_argument("--agent-model", help="Execution model; defaults to the authoring model.")
    parser.add_argument("--judge-model", default=DEFAULT_JUDGE_MODEL, help="OpenAI model used for the tool-free semantic review.")
    parser.add_argument("--blocked-slack", type=int, default=10, help="Minimum spare steps beyond the longest path, shared by all agents.")
    parser.add_argument("--max-evaluations", type=int, default=MAX_EVALUATIONS)
    parser.add_argument("--timeout", type=float, default=30, help="Static-analysis time limit per attempt, in seconds.")
    parser.add_argument("--max-tokens", type=int, help="Override the model's reported maximum output tokens.")
    arguments = parser.parse_args()
    if not re.fullmatch(r"[a-z][a-z0-9_]*", arguments.name) or arguments.name == "pipeline":
        parser.error("Use a lowercase task name other than 'pipeline'.")
    if arguments.winning_strategies is not None:
        invalid_count = arguments.winning_strategies < 1 if arguments.family == "winning" else arguments.winning_strategies != 0
        if invalid_count:
            parser.error("--winning-strategies must be positive for winning cases, or zero for best_effort cases.")
    if arguments.blocked_slack < 0 or arguments.max_evaluations < 1 or arguments.timeout <= 0:
        parser.error("Slack must be nonnegative and analysis limits must be positive.")
    if not arguments.judge_model.startswith("openai/"):
        parser.error("--judge-model must be an OpenAI model ID prefixed with openai/.")
    destination = CASE_DIRECTORY / arguments.name / arguments.size
    if destination.exists():
        parser.error(f"Case already exists: {destination}")
    load_dotenv()
    if arguments.max_tokens is None:
        try:
            arguments.max_tokens = get_model_info(arguments.model)["max_output_tokens"]
        except Exception:
            parser.error("Cannot determine the model's output limit; specify --max-tokens explicitly.")
    if not isinstance(arguments.max_tokens, int) or arguments.max_tokens < 1:
        parser.error("The output limit must be positive; specify --max-tokens explicitly.")
    print(f"------------------------------")
    print(f"Authoring with {arguments.model}.\nOutput limit: {arguments.max_tokens:,} tokens.")
    print(f"------------------------------")
    try:
        draft, record = author_case(arguments)
    except RuntimeError as error:
        parser.exit(1, f"Error: {error}\nNo accepted case was created; saved attempts and valid drafts were preserved.\n")
    write_case(destination, draft, arguments.agent_model or arguments.model, record)
    print(f"Saved {destination}. {'Accepted' if record['status'] == 'accepted' else 'Needs human review'}.")
    if record["judge"].get("error"):
        print(f"Judge review incomplete: {record['judge']['error'].splitlines()[0]}")
    if record["status"] == "needs_review":
        parser.exit(2, "Case saved for human review; it is not automatically accepted.\n")


if __name__ == "__main__":
    main()
