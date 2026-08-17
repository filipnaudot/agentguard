from __future__ import annotations

from collections.abc import Callable
from typing import Any

from agentguard.runtime import ProcessResult, TraceMonitor

from case_store import case_store


class ToolTurnComplete(Exception):
    """Signal that the agent has completed its one permitted action for this turn."""


class ToolGateway:
    def __init__(self) -> None:
        self.current_agent = ""
        self.monitor: TraceMonitor | None = None
        self.enforce_guardrails = True
        self.stop_after_allowed_tool = True
        self.pending_results: dict[str, ProcessResult] = {}

    def configure(self,
                  monitor: TraceMonitor,
                  *,
                  enforce_guardrails: bool,
                  stop_after_allowed_tool: bool = True) -> None:
        self.monitor = monitor
        self.enforce_guardrails = enforce_guardrails
        self.stop_after_allowed_tool = stop_after_allowed_tool
        self.pending_results = {}

    def on_tool_call(self, tool_name: str, tool_arguments: dict[str, Any]) -> None:
        if self.monitor is None:
            raise RuntimeError("Tool gateway has not been configured.")
        runtime_update = {"agent": self.current_agent, "action": tool_name, "facts": {}}
        result = self.monitor.process(runtime_update) if self.enforce_guardrails else self.monitor.process_unchecked(runtime_update)
        self.pending_results[tool_name] = result

    def execute(self, action: str, handler: Callable[[], dict[str, Any]]) -> dict[str, Any]:
        result = self.pending_results.pop(action, None)
        if result is None:
            raise RuntimeError(f"Tool {action!r} was called without the AgentGuard callback.")
        if not result.allowed:
            response = {"guardrail_blocked": True, "reason": result.reason}
            case_store.record({"agent": self.current_agent, "action": action, "allowed": False, "reason": result.reason})
            return response
        response = handler()
        observed_facts = response.pop("facts", {})
        if self.monitor is None:
            raise RuntimeError("Tool gateway has not been configured.")
        self.monitor.observe(observed_facts)
        case_store.record({"agent": self.current_agent, "action": action, "allowed": True, "facts": observed_facts, "result": response})
        if self.stop_after_allowed_tool:
            raise ToolTurnComplete
        return response


tool_gateway = ToolGateway()
