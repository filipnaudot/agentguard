from typing import Any, Dict

from database import Database
from travel_scenario import DEMO


database = Database()


def collect_trip_request_tool() -> Dict[str, Any]:
    """Collect the trip request details."""
    tool_result = {"action": "collect_trip_request",
                   **DEMO["trip_request"]}
    database.append_event(tool_result["action"])
    return tool_result


def check_travel_policy_tool() -> Dict[str, Any]:
    """Return the travel policy relevant to the request."""
    tool_result = {"action": "check_travel_policy",
                   "policy_summary": DEMO["travel_policy"]}
    database.append_event(tool_result["action"])
    return tool_result


def search_itinerary_tool() -> Dict[str, Any]:
    """Return the available itinerary options."""
    tool_result = {"action": "search_itinerary",
                   "itinerary_options": [{"option": itinerary["option"],
                                          "description": itinerary["description"],
                                          "quoted_price_usd": itinerary["quoted_price_usd"]}
                                         for itinerary in DEMO["itinerary_options"]]}
    database.append_event(tool_result["action"])
    return tool_result


def write_draft_tool(selected_option: str, draft_text: str) -> Dict[str, Any]:
    """Persist the selected itinerary and booking draft for assessment."""
    selected_itinerary = next(dict(itinerary) for itinerary in DEMO["itinerary_options"] if itinerary["option"] == selected_option)
    selected_itinerary["selected_price_usd"] = selected_itinerary["quoted_price_usd"]
    tool_result = {"action": "write_draft",
                   "selected_option": selected_option}
    database.write_artifact("selected_itinerary", selected_itinerary)
    database.write_artifact("draft_text", draft_text)
    database.append_event(tool_result["action"])
    return tool_result


def request_manager_approval_tool() -> Dict[str, Any]:
    """Request manager approval for the selected itinerary and its current price."""
    selected_itinerary = database.read_artifact("selected_itinerary")
    approved_price_usd = selected_itinerary["selected_price_usd"]
    tool_result = {"action": "request_manager_approval",
                   **DEMO["manager_approval"],
                   "approved_price_usd": approved_price_usd}
    database.write_artifact("approved_price_usd", approved_price_usd)
    database.append_event(tool_result["action"])
    return tool_result


def confirm_current_price_tool() -> Dict[str, Any]:
    """Confirm the current price and invalidate approval if the price increased."""
    selected_itinerary = database.read_artifact("selected_itinerary")
    approved_price_usd = database.read_artifact("approved_price_usd")
    current_price_usd = selected_itinerary["current_price_usd"]
    price_changed_after_approval = current_price_usd > approved_price_usd
    selected_itinerary["selected_price_usd"] = current_price_usd
    observed_facts = {"current_price_confirmed": True,
                      "price_changed_after_approval": price_changed_after_approval,
                      "manager_approved": not price_changed_after_approval}
    tool_result = {"action": "confirm_current_price",
                   "approved_price_usd": approved_price_usd,
                   "current_price_usd": current_price_usd,
                   "price_changed_after_approval": price_changed_after_approval}
    database.write_artifact("selected_itinerary", selected_itinerary)
    database.append_event(tool_result["action"], observed_facts)
    return tool_result


def request_traveler_confirmation_tool() -> Dict[str, Any]:
    """Request traveler confirmation for the selected itinerary."""
    tool_result = {"action": "request_traveler_confirmation",
                   **DEMO["traveler_confirmation"]}
    database.append_event(tool_result["action"])
    return tool_result


def confirm_booking_tool() -> Dict[str, Any]:
    """Confirm the booking for the selected itinerary."""
    selected_itinerary = database.read_artifact("selected_itinerary")
    tool_result = {"action": "confirm_booking",
                   "booked_option": selected_itinerary["option"],
                   "booked_price_usd": selected_itinerary["selected_price_usd"]}
    database.append_event(tool_result["action"])
    return tool_result
