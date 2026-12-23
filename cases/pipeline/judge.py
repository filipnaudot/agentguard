"""A tool-free autom8 judge with strict output and an auditable response."""

import json
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

from autom8 import Agent, AgentResult
from openai import OpenAIError

from cases.pipeline.judge_schema import Judgment
from cases.pipeline.judge_report import ACCEPTANCE, judgment_status, save_judgment


DEFAULT_JUDGE_MODEL = "openai/gpt-6.3-astra"
JUDGE_MAX_TOKENS = 16000



class JudgeError(RuntimeError):
    pass



def check_complete(result: AgentResult) -> None:
    # A refusal has no output text, so it is rejected as an empty reply.
    if result.tool_calls or not result.response or any(item.get("status") == "incomplete" for item in result.response_items):
        raise JudgeError("Judge returned an incomplete response, refusal, empty reply, or tool call; no verdict was accepted.")


def check_evidence(judgment: Judgment, payload: dict) -> None:
    for finding in judgment.findings:
        value = payload
        try:
            for token in finding.location[1:].split("/"):
                token = token.replace("~1", "/").replace("~0", "~")
                if isinstance(value, list) and (not token.isdecimal() or (len(token) > 1 and token.startswith("0"))):
                    raise ValueError("Invalid array index.")
                value = value[int(token)] if isinstance(value, list) else value[token]
        except (KeyError, IndexError, TypeError, ValueError) as error:
            raise JudgeError(f"Judge cited an unknown case location: {finding.location}") from error
        text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, sort_keys=True)
        if finding.evidence not in text:
            raise JudgeError(f"Judge evidence does not match the cited case location: {finding.location}")


def judge_case(case: dict, analysis: dict, model: str = DEFAULT_JUDGE_MODEL) -> dict:
    if analysis["status"] != "passed":
        raise JudgeError("Static validation must pass before judging.")
    if not model.startswith("openai/"):
        raise JudgeError("The judge requires an OpenAI model ID prefixed with openai/.")
    instructions = Path(__file__).with_name("judge_prompt.md").read_text(encoding="utf-8")
    payload = deepcopy({"case": case, "static_report": analysis})
    response_format = {"type": "json_schema", "json_schema": {"name": "case_judgment", "strict": True, "schema": Judgment.model_json_schema()}}
    agent = Agent(model=model, system_prompt=instructions, tool_registry={}, max_completion_tokens=JUDGE_MAX_TOKENS, reasoning_effort="medium")
    record = {"checked_at": datetime.now(timezone.utc).isoformat(), "model": model, "reasoning_effort": "medium",
              "max_completion_tokens": JUDGE_MAX_TOKENS, "prompt": instructions, "input": payload, "response_format": response_format,
              "status": "error", "judgment": None, "attempts": []}
    message = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    for _ in range(2):
        result, judgment, error_message = None, None, None
        try:
            result = agent.invoke(message, response_format=response_format)
            check_complete(result)
            judgment = Judgment.model_validate_json(result.response)
            check_evidence(judgment, payload)
        except OpenAIError as error:
            error_message = f"Judge API request failed: {error}"
        except (JudgeError, ValueError) as error:
            error_message = str(error)
        record["response"] = {"items": result.response_items, "cost_usd": result.cost_usd} if result else None
        candidate = judgment.model_dump(mode="json") if judgment else None
        record["attempts"].append({"response": record["response"], "judgment": candidate, "error": error_message})
        if error_message is None:
            record.update(status="completed", judgment=candidate)
            record.pop("error", None)
            return record
        record["error"] = error_message
        message = (f"Your review failed validation: {error_message}\nCorrect only your structured review, not the case. "
                   "Preserve supported assessments, correct citations or inconsistent scores, and copy evidence exactly from the supplied case.")
    return record
