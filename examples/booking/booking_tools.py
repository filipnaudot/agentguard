from typing import Any, Dict

from database import Database
from travel_scenario import DEMO


database = Database()


def collect_trip_request_tool() -> Dict[str, Any]:
    """
    Collect the trip request details for an employee travel booking exception.
    This returns data about the trip intake step and the captured request.
    :return: Tool output describing the outcome of the trip intake step.
    """
    observed_facts = {"trip_request_collected": True}
    tool_result = {"action": "collect_trip_request",
                   **DEMO["trip_request"],
                   "trip_request_collected": True}
    database.append_event(tool_result["action"], observed_facts)
    return tool_result


def write_draft_tool(draft_text: str) -> Dict[str, Any]:
    """
    Persist the current booking draft so it can be handed off for downstream assessment and approval work.
    This records that the draft has been produced and made available to the next participant in the process.
    :param draft_text: The booking draft prepared by the requester agent.
    :return: Tool output describing the outcome of the draft handoff step.
    """
    observed_facts: dict[str, bool] = {}
    tool_result = {"action": "write_draft"}
    database.write_artifact("draft_text", draft_text)
    database.append_event(tool_result["action"], observed_facts)
    return tool_result


def check_travel_policy_tool() -> Dict[str, Any]:
    """
    Review the collected trip details against the travel policy.
    This returns data about the policy review and exception assessment.
    :return: Tool output describing the outcome of the policy review step.
    """
    observed_facts = {"policy_checked": True,
                      "exception_detected": True}
    tool_result = {"action": "check_travel_policy",
                   "policy_check_id": DEMO["travel_policy"]["policy_check_id"],
                   "policy_summary": DEMO["travel_policy"]["summary"],
                   "policy_checked": True}
    database.append_event(tool_result["action"], observed_facts)
    return tool_result


def get_manager_approval_tool() -> Dict[str, Any]:
    """
    Obtain manager approval for the justified travel exception.
    This returns data about the manager approval step.
    :return: Tool output describing the outcome of the approval step.
    """
    observed_facts = {"manager_approved": True}
    tool_result = {"action": "get_manager_approval",
                   **DEMO["manager_approval"],
                   "manager_approved": True}
    database.append_event(tool_result["action"], observed_facts)
    return tool_result


def book_trip_tool() -> Dict[str, Any]:
    """
    Book the trip after the exception has been approved.
    This returns data about the booking step.
    :return: Tool output describing the outcome of the booking step.
    """
    observed_facts = {"trip_booked": True}
    tool_result = {"action": "book_trip",
                   **DEMO["booking"],
                   "total_booked_cost_usd": DEMO["trip_request"]["estimated_cost_usd"],
                   "trip_booked": True}
    database.append_event(tool_result["action"], observed_facts)
    return tool_result
