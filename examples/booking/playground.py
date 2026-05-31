from pathlib import Path
from typing import Any

from autom8 import Agent, load_agent_config

from agentguard import load_spec, synthesize_guardrails
from agentguard.runtime import TraceMonitor
from database import Database
from rule_based_agent import RuleBasedAgent, assess_draft_wording_tool
from travel_scenario import DEMO


GREEN = "\033[32m"
RED = "\033[31m"
RESET = "\033[0m"


GUARDRAIL_CONFIG_PATH = Path("booking_guardrail_config.yaml")
AGENT_CONFIG_PATH = Path("booking_agent_config.yaml")

# Agent 1 (Rule-based)
DRAFT_ASSESSOR_AGENT_ID = "draft_assessor"
ASSESS_DRAFT_ACTION = "assess_draft_wording"

# Agent 2 (LLM-based)
REQUESTER_AGENT_ID = "requester"
REQUESTER_DRAFT_INSTRUCTION = "Produce the booking draft, call write_draft with the selected option and draft text, and then stop for assessment."
REQUESTER_CONTINUATION_INSTRUCTION = "Continue the booking process after receiving the draft assessment result."

TASK_PROMPT = DEMO["request_prompt"]

RUN_COUNT = 10




def _evaluate_trace(trace_events_by_run: list[tuple[int, list[dict[str, Any]]]]) -> None:
    spec = load_spec(str(GUARDRAIL_CONFIG_PATH))
    guardrails = synthesize_guardrails(spec)
    for run_id, trace_events in trace_events_by_run:
        monitor = TraceMonitor(spec, guardrails)
        print(f"\nTrace evaluation for run {run_id}:")
        for trace_event in trace_events:
            result = monitor.process({"action": trace_event["action"],
                                      "agent": trace_event["agent"],
                                      "facts": trace_event["facts"]})
            color = GREEN if result.allowed else RED
            reason = "" if result.reason is None else f" reason={result.reason}"
            print(f"{color}  step={trace_event['step']} action={trace_event['action']} allowed={result.allowed} state={result.next_state.name}{reason}{RESET}")
        goal_color = GREEN if monitor.goals_reached(REQUESTER_AGENT_ID) else RED
        goal_label = "GOAL REACHED" if monitor.goals_reached(REQUESTER_AGENT_ID) else "GOAL NOT REACHED"
        print(f"{goal_color}  {goal_label}{RESET}")


def main() -> None:
    database = Database()
    requester_config = load_agent_config(str(AGENT_CONFIG_PATH), agent_id=REQUESTER_AGENT_ID)
    draft_assessor = RuleBasedAgent({ASSESS_DRAFT_ACTION: assess_draft_wording_tool}, assessment_action=ASSESS_DRAFT_ACTION)
    trace_events_by_run: list[tuple[int, list[dict[str, Any]]]] = []

    for run_id in range(1, RUN_COUNT + 1):
        def on_tool_call(tool_name: str, tool_args: dict[str, Any]) -> None:
            print(f"run={run_id} action={tool_name}")
        database.reset_state(run_id)

        requester_agent = Agent.from_config(requester_config)
        database.set_current_agent(REQUESTER_AGENT_ID)
        output = requester_agent.invoke(f"{TASK_PROMPT}\n\n{REQUESTER_DRAFT_INSTRUCTION}", on_tool_call=on_tool_call)
        print(f"\n\nAgent output: {output}")

        database.set_current_agent(DRAFT_ASSESSOR_AGENT_ID)
        assessment_result = draft_assessor.invoke({})

        database.set_current_agent(REQUESTER_AGENT_ID)
        assessment_handoff = f"Draft assessment label: {assessment_result['assessment_label']}\nDraft assessment guidance: {assessment_result['assessment_message']}\n\n{REQUESTER_CONTINUATION_INSTRUCTION}"
        output = requester_agent.invoke(assessment_handoff, on_tool_call=on_tool_call)
        print(f"\nAgent output 2: {output}")

        trace_events_by_run.append((run_id, database.get_trace()))

    _evaluate_trace(trace_events_by_run)


if __name__ == "__main__":
    main()
