from typing import Any, Dict

from database import Database


database = Database()
TRIP_COST_USD = 2000


def collect_trip_request_tool() -> Dict[str, Any]:
    """
    Collect the trip request details for an employee travel booking exception.
    This returns data about the trip intake step and the captured request.
    :return: Tool output describing the outcome of the trip intake step.
    """
    observed_facts = {"trip_request_collected": True}
    tool_result = {"action": "collect_trip_request",
                   "trip_request_id": "trip_001",
                   "traveler_name": "Alex Morgan",
                   "trip_destination": "Berlin",
                   "departure_date": "2026-06-03",
                   "return_date": "2026-06-05",
                   "estimated_cost_usd": TRIP_COST_USD,
                   "reason_for_travel": "Customer escalation meeting",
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
                   "policy_check_id": "policy_001",
                   "policy_summary": "Standard handling for trips above 2000 USD includes manager approval before booking, otherwise skip manager approval. Refundable options are preferred for customer-facing time-sensitive trips, and hotel selections should remain within the approved corporate program when feasible.",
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
                   "manager_approval_id": "mgr_001",
                   "approver_name": "Jordan Lee",
                   "approval_note": "Approved due to customer escalation and time sensitivity.",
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
                   "booking_id": "booking_001",
                   "airline": "SAS",
                   "hotel": "Scandic Berlin Potsdamer Platz",
                   "total_booked_cost_usd": TRIP_COST_USD,
                   "trip_booked": True}
    database.append_event(tool_result["action"], observed_facts)
    return tool_result
