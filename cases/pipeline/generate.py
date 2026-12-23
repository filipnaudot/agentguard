"""Generate inspectable case drafts without generating executable code."""

import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import yaml
from dotenv import load_dotenv
from litellm import completion

from cases.pipeline.case_config import CaseDraft


CASE_DIRECTORY = Path(__file__).resolve().parents[1]
ACTION_COUNTS = {"small": (8, 12), "medium": (16, 24), "large": (32, 48), "extra_large": (64, 96)}


def build_messages(brief: str, size: str, family: str) -> list[dict[str, str]]:
    minimum_actions, maximum_actions = ACTION_COUNTS[size]
    instructions = Path(__file__).with_name("generation_prompt.md").read_text(encoding="utf-8")
    request = {"brief": brief, "family": family, "size": size, "action_count": [minimum_actions, maximum_actions],
               "schema": CaseDraft.model_json_schema()}
    return [{"role": "system", "content": instructions}, {"role": "user", "content": json.dumps(request, indent=2)}]


def write_case(destination: Path, draft: CaseDraft, agent_model: str, record: dict) -> None:
    case_identifier = f"{destination.parent.name}/{destination.name}"
    agents = {"defaults": {"model": agent_model, "max_completion_tokens": 10000, "tool_choice": "auto", "parallel_tool_calls": False},
              "agents": [{"id": agent.id, "system_prompt": draft.prompts[agent.id], "tool_names": agent.available_actions}
                         for agent in draft.spec.agents]}
    documents = {"spec.yaml": draft.spec.model_dump(by_alias=True, mode="json", exclude_defaults=True), "agents.yaml": agents,
                 "tools.yaml": {name: tool.model_dump(mode="json", exclude_defaults=True) for name, tool in draft.tools.items()}}
    files = {name: yaml.safe_dump(document, sort_keys=False, allow_unicode=True, width=150) for name, document in documents.items()}
    files["generation.json"] = json.dumps(record, indent=2, ensure_ascii=False) + "\n"
    files["README.md"] = (f"# {draft.title}\n\n{draft.summary}\n\nRun from the repository root:\n\n```bash\n"
                          f"python -m cases.pipeline.benchmark --cases {case_identifier} --runs 20\n"
                          f"python -m cases.pipeline.render_guardrail_html cases/{case_identifier}/spec.yaml "
                          f"cases/{case_identifier}/graph.html\n```\n\n"
                          "| Check | Result |\n| --- | --- |\n| Format and bindings | Passed |\n"
                          "| Strategy analysis | Pending |\n| LLM judge | Pending |\n| Acceptance | Draft |\n")
    destination.mkdir(parents=True)
    for name, content in files.items():
        (destination / name).write_text(content, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate a complete case draft; no strategy certification or judging is performed.")
    parser.add_argument("--name", required=True, help="Task folder under cases/, using lowercase letters, numbers, and underscores.")
    parser.add_argument("--brief", required=True, help="Domain, task, constraints, and desired sources of difficulty.")
    parser.add_argument("--size", choices=ACTION_COUNTS, default="small", help="Target action count; see cases/README.md.")
    parser.add_argument("--family", choices=("winning", "best_effort"), default="winning", help="Requested design, pending formal verification.")
    parser.add_argument("--model", required=True, help="Authoring model, using the same provider/model syntax as autom8.")
    parser.add_argument("--agent-model", help="Execution model; defaults to the authoring model.")
    parser.add_argument("--max-tokens", type=int, default=16000)
    arguments = parser.parse_args()
    if not re.fullmatch(r"[a-z][a-z0-9_]*", arguments.name) or arguments.name == "pipeline" or arguments.max_tokens < 1:
        parser.error("Use a lowercase task name other than 'pipeline' and a positive --max-tokens.")
    destination = CASE_DIRECTORY / arguments.name / arguments.size
    if destination.exists():
        parser.error(f"Case already exists: {destination}")
    load_dotenv()
    messages = build_messages(arguments.brief, arguments.size, arguments.family)
    response = completion(model=arguments.model, messages=messages, response_format={"type": "json_object"}, max_tokens=arguments.max_tokens)
    raw_response = response.choices[0].message.content
    if response.choices[0].finish_reason != "stop" or not raw_response:
        raise ValueError("Generation did not finish normally; no case was written. Increase --max-tokens if truncated.")
    draft = CaseDraft.model_validate_json(raw_response)
    minimum_actions, maximum_actions = ACTION_COUNTS[arguments.size]
    if not minimum_actions <= len(draft.spec.actions) <= maximum_actions:
        raise ValueError(f"Expected {minimum_actions}–{maximum_actions} actions; got {len(draft.spec.actions)}. No case was written.")
    record = {"created_at": datetime.now(timezone.utc).isoformat(), "request": vars(arguments), "messages": messages,
              "response": response.model_dump(mode="json"), "status": "draft"}
    write_case(destination, draft, arguments.agent_model or arguments.model, record)
    print(f"Created {destination}. Format checked; strategy analysis and LLM judging are pending.")


if __name__ == "__main__":
    main()
