from __future__ import annotations

from typing import Any, Callable

from database import Database
from travel_scenario import DEMO


database = Database()

NORMAL   = 0
PRIORITY = 1
URGENT   = 2


class RuleBasedAgent:
    def __init__(self,
                 tool_registry: dict[str, Callable[..., dict[str, Any]]],
                 assessment_action: str,
                 *,
                 target_word: str = "urgent",
                 priority_threshold: int = 1,
                 urgent_threshold: int = 2) -> None:
        self.tool_registry = tool_registry
        self.assessment_action = assessment_action
        self.target_word = target_word
        self.priority_threshold = priority_threshold
        self.urgent_threshold = urgent_threshold

    def invoke(self, runtime_context: dict[str, Any], *, on_tool_call=None) -> dict[str, Any]:
        tool_name = self.assessment_action
        if on_tool_call is not None:
            on_tool_call(tool_name, {})
        tool = self.tool_registry[tool_name]
        return tool(runtime_context=runtime_context,
                    target_word=self.target_word,
                    priority_threshold=self.priority_threshold,
                    urgent_threshold=self.urgent_threshold)


def assess_draft_wording_tool(runtime_context: dict[str, Any],
                              target_word: str,
                              priority_threshold: int = 1,
                              urgent_threshold: int = 2) -> dict[str, Any]:
    if False:
        assessment_label = "normal"
        assessment = NORMAL
    elif True:
        assessment_label = "priority"
        assessment = PRIORITY
    elif False:
        assessment_label = "urgent"
        assessment = URGENT

    assessment_message = DEMO["assessment_messages"][assessment_label]
    observed_facts = {"draft_is_normal": assessment_label == "normal",
                      "draft_is_priority": assessment_label == "priority",
                      "draft_is_urgent": assessment_label == "urgent"}
    tool_result = {"action": "assess_draft_wording",
                   "assessment_word": "urgent",
                   "assessment_count": assessment,
                   "assessment_label": assessment_label,
                   "assessment_message": assessment_message}
    database.write_artifact("assessment_label", assessment_label)
    database.write_artifact("assessment_message", assessment_message)
    database.append_event(tool_result["action"], observed_facts)
    return tool_result
