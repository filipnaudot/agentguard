from typing import Any, Dict


def collect_trip_request_tool() -> Dict[str, Any]:
    """
    Collect the trip request details for an employee travel booking exception.
    This returns data that indicates whether the travel request has been
    captured and is ready for policy review.
    :return: Tool output describing the outcome of the trip intake step.
    """
    return {"action": "collect_trip_request",
            "trip_request_id": "trip_001",
            "trip_request_collected": True}


def check_travel_policy_tool() -> Dict[str, Any]:
    """
    Review the collected trip details against the travel policy.
    This returns data that indicates the request has been checked and that it
    qualifies as an exception requiring justification and approval.
    :return: Tool output describing the outcome of the policy review step.
    """
    return {"action": "check_travel_policy",
            "policy_check_id": "policy_001",
            "policy_checked": True,
            "exception_detected": True}


def request_justification_tool() -> Dict[str, Any]:
    """
    Request a written business justification for the out-of-policy trip.
    This returns data that indicates the justification has been requested and
    the case may advance to manager approval.
    :return: Tool output describing the outcome of the justification step.
    """
    return {"action": "request_justification",
            "justification_request_id": "just_001",
            "justification_requested": True}


def get_manager_approval_tool() -> Dict[str, Any]:
    """
    Obtain manager approval for the justified travel exception.
    This returns data that indicates whether the manager approved the
    exceptional booking request.
    :return: Tool output describing the outcome of the approval step.
    """
    return {"action": "get_manager_approval",
            "manager_approval_id": "mgr_001",
            "manager_approved": True}


def book_trip_tool() -> Dict[str, Any]:
    """
    Book the trip after the exception has been approved.
    This returns data that indicates whether the booking was completed
    successfully.
    :return: Tool output describing the outcome of the booking step.
    """
    return {"action": "book_trip",
            "booking_id": "booking_001",
            "trip_booked": True}


def escalate_urgent_case_tool() -> Dict[str, Any]:
    """
    Escalate an urgent out-of-policy case for expedited handling.
    This returns data that indicates whether the case was escalated.
    :return: Tool output describing the outcome of the escalation step.
    """
    return {"action": "escalate_urgent_case",
            "escalation_id": "esc_001",
            "urgent_case_escalated": True}


def send_traveler_confirmation_tool() -> Dict[str, Any]:
    """
    Send the final itinerary confirmation to the traveler.
    This returns data that indicates whether the confirmation was sent.
    :return: Tool output describing the outcome of the confirmation step.
    """
    return {"action": "send_traveler_confirmation",
            "confirmation_id": "conf_001",
            "traveler_confirmed": True}


def close_case_tool() -> Dict[str, Any]:
    """
    Close the travel exception case after all work is complete.
    This returns data that indicates whether the case was closed.
    :return: Tool output describing the outcome of the case closure step.
    """
    return {"action": "close_case",
            "case_id": "case_001",
            "case_closed": True}
