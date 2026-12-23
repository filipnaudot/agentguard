from __future__ import annotations

from typing import Any


class CaseStore:
    def __init__(self) -> None:
        self.reset()

    def reset(self, enterprise_sso_required: bool = False, *, case_request: str = "",
              environment_outcomes: dict[str, dict[str, bool]] | None = None) -> None:
        self.events: list[dict[str, Any]] = []
        self.latest_result: dict[str, Any] = {}
        self.environment_outcomes = {action: dict(outcome) for action, outcome in (environment_outcomes or {}).items()}
        self.case = {"request": case_request,
                     "requested_vendor": {"name": "Northstar Analytics", "data_access": "Customer usage events",
                                          "security_evidence": "Not yet available"},
                     "approved_alternative": {"name": "SignalBoard", "fit": "Supports the launch reporting requirement",
                                              "availability": "Can be enabled today"},
                     "exception_review": {"status": "Not started", "assessment": "Not started"},
                     "integration_requirements": {"enterprise_sso_required": enterprise_sso_required}}

    def record(self, event: dict[str, Any]) -> None:
        self.events.append(event)
        if "result" in event: self.latest_result = dict(event["result"])


case_store = CaseStore()
