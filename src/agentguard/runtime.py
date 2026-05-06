"""Runtime monitoring interface for observing agent events."""

from typing import Any


class RuntimeMonitor:
    def __init__(self, spec: object, guardrails: object) -> None:
        self.spec = spec
        self.guardrails = guardrails

    def observe(self, event: dict[str, Any]) -> object:
        raise NotImplementedError("RuntimeMonitor.observe is not implemented yet.")
