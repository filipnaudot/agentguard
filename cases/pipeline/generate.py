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

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from cases.pipeline.case_config import CaseDraft
from agentguard.finite_synthesis import synthesize_finite_best_effort
from agentguard.synthesis import _compile_actions


CASE_DIRECTORY = Path(__file__).resolve().parents[1]
ACTION_COUNTS = {"small": (8, 12), "medium": (16, 24), "large": (32, 48), "extra_large": (64, 96)}
MAX_ATTEMPTS = 10
MAX_EVALUATIONS = 100000


def build_messages(brief: str, size: str, family: str, winning_strategies: int | None = None) -> list[dict[str, str]]:
    minimum_actions, maximum_actions = ACTION_COUNTS[size]
    instructions = Path(__file__).with_name("generation_prompt.md").read_text(encoding="utf-8")
    request = {"brief": brief, "family": family, "size": size, "action_count": [minimum_actions, maximum_actions],
               "winning_strategies": winning_strategies, "schema": CaseDraft.model_json_schema()}
    return [{"role": "system", "content": instructions}, {"role": "user", "content": json.dumps(request, indent=2)}]


def validate_case(draft: CaseDraft, size: str, family: str, winning_strategies: int | None) -> dict:
    minimum_actions, maximum_actions = ACTION_COUNTS[size]
    if not minimum_actions <= len(draft.spec.actions) <= maximum_actions:
        raise ValueError(f"Expected {minimum_actions}–{maximum_actions} actions; got {len(draft.spec.actions)}.")

    def check_budget(completed: int, total: int) -> None:
        if total > MAX_EVALUATIONS:
            raise ValueError(f"Synthesis needs {total} strategy/scenario evaluations; limit is {MAX_EVALUATIONS}. Simplify the branching.")

    strategy = synthesize_finite_best_effort(draft.spec, _compile_actions(draft.spec), check_budget)
    winning_count = strategy.retained_strategy_count if strategy.strategy_kind == "winning" else 0
    if strategy.strategy_kind != family:
        raise ValueError(f"Expected family {family}; found {strategy.strategy_kind} with {winning_count} winning strategies.")
    if winning_strategies is not None and winning_count != winning_strategies:
        raise ValueError(f"Expected exactly {winning_strategies} winning strategies; found {winning_count}.")
    if family == "winning" and winning_strategies is None and winning_count < 2:
        raise ValueError(f"Expected at least 2 winning strategies; found {winning_count}.")
    if family == "best_effort" and strategy.retained_strategy_count < 2:
        raise ValueError(f"Expected at least 2 retained best-effort strategies; found {strategy.retained_strategy_count}.")
    return {"family": strategy.strategy_kind, "winning_strategies": winning_count, "retained_strategies": strategy.retained_strategy_count,
            "candidate_profiles": strategy.candidate_strategy_count, "environment_scenarios": strategy.environment_scenario_count}


def author_case(arguments: argparse.Namespace) -> tuple[CaseDraft, dict]:
    messages = build_messages(arguments.brief, arguments.size, arguments.family, arguments.winning_strategies)
    attempts = []
    for attempt in range(1, MAX_ATTEMPTS + 1):
        print(f"Authoring attempt {attempt}/{MAX_ATTEMPTS}.")
        response = completion(model=arguments.model, messages=messages, response_format={"type": "json_object"}, max_tokens=arguments.max_tokens)
        raw_response = response.choices[0].message.content
        attempts.append({"response": response.model_dump(mode="json")})
        try:
            if response.choices[0].finish_reason != "stop" or not raw_response:
                raise ValueError("Generation did not finish normally. Return a complete, concise JSON object.")
            draft = CaseDraft.model_validate_json(raw_response)
            analysis = validate_case(draft, arguments.size, arguments.family, arguments.winning_strategies)
        except ValueError as error:
            attempts[-1]["error"] = str(error)
            print(f"Validation failed: {error}")
            messages.extend([{"role": "assistant", "content": raw_response or "No output."},
                             {"role": "user", "content": f"Validation failed: {error}\nReturn the complete corrected case as JSON."}])
            continue
        return draft, {"created_at": datetime.now(timezone.utc).isoformat(), "request": vars(arguments), "messages": messages,
                       "response": attempts[-1]["response"], "attempts": attempts, "analysis": analysis, "status": "draft"}
    raise RuntimeError(f"The model could not produce a valid case after {MAX_ATTEMPTS} attempts. Last failure: {attempts[-1]['error']}")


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
    analysis_rows = ("| Strategy analysis | Passed |\n"
                     f"| Winning strategies | {analysis['winning_strategies']} |\n"
                     f"| Retained strategies | {analysis['retained_strategies']} |\n") if analysis else "| Strategy analysis | Pending |\n"
    files["README.md"] = (f"# {draft.title}\n\n{draft.summary}\n\nRun from the repository root:\n\n```bash\n"
                          f"python -m cases.pipeline.benchmark --cases {case_identifier} --runs 20\n"
                          f"python -m cases.pipeline.render_guardrail_html cases/{case_identifier}/spec.yaml "
                          f"cases/{case_identifier}/graph.html\n```\n\n"
                          "| Check | Result |\n| --- | --- |\n| Format and bindings | Passed |\n"
                          f"{analysis_rows}| LLM judge | Pending |\n| Acceptance | Draft |\n")
    destination.mkdir(parents=True)
    for name, content in files.items():
        (destination / name).write_text(content, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate a case, check its strategy count, and repair failed drafts up to 10 attempts.")
    parser.add_argument("--name", required=True, help="Task folder under cases/, using lowercase letters, numbers, and underscores.")
    parser.add_argument("--brief", required=True, help="Domain, task, constraints, and desired sources of difficulty.")
    parser.add_argument("--size", choices=ACTION_COUNTS, default="small", help="Target action count; see cases/README.md.")
    parser.add_argument("--family", choices=("winning", "best_effort"), default="winning")
    parser.add_argument("--winning-strategies", type=int, help="Exact winning-strategy count; otherwise at least two for winning cases.")
    parser.add_argument("--model", required=True, help="Authoring model, using the same provider/model syntax as autom8.")
    parser.add_argument("--agent-model", help="Execution model; defaults to the authoring model.")
    parser.add_argument("--max-tokens", type=int, help="Override the model's reported maximum output tokens.")
    arguments = parser.parse_args()
    if not re.fullmatch(r"[a-z][a-z0-9_]*", arguments.name) or arguments.name == "pipeline":
        parser.error("Use a lowercase task name other than 'pipeline'.")
    if arguments.winning_strategies is not None:
        invalid_count = arguments.winning_strategies < 1 if arguments.family == "winning" else arguments.winning_strategies != 0
        if invalid_count:
            parser.error("--winning-strategies must be positive for winning cases, or zero for best_effort cases.")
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
        parser.exit(1, f"Error: {error}\nNo case was written.\n")
    write_case(destination, draft, arguments.agent_model or arguments.model, record)
    print(f"Created {destination}. Format and strategy counts checked; LLM judging is pending.")


if __name__ == "__main__":
    main()
