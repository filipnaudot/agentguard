from __future__ import annotations

from collections.abc import Callable
from typing import Any

from autom8 import ToolResult

from agentguard.runtime import ProcessResult, TraceMonitor

from case_store import case_store


class ToolGateway:
    def __init__(self) -> None:
        self.current_agent = ""
        self.monitor: TraceMonitor | None = None
        self.enforce_guardrails = True
        self.pending_results: dict[str, tuple[ProcessResult, bool]] = {}

    def configure(self,
                  monitor: TraceMonitor,
                  *,
                  enforce_guardrails: bool) -> None:
        self.monitor = monitor
        self.enforce_guardrails = enforce_guardrails
        self.pending_results = {}

    def on_tool_call(self, tool_name: str, tool_arguments: dict[str, Any]) -> None:
        if self.monitor is None:
            raise RuntimeError("Tool gateway has not been configured.")
        runtime_update = {"agent": self.current_agent, "action": tool_name, "facts": {}}
        trace_violation = not self.enforce_guardrails and self._trace_violation(tool_name)
        result = self.monitor.process(runtime_update) if self.enforce_guardrails else self.monitor.process_unchecked(runtime_update)
        self.pending_results[tool_name] = result, trace_violation

    def _trace_violation(self, action: str) -> bool:
        if self.monitor is None:
            raise RuntimeError("Tool gateway has not been configured.")
        action_model = self.monitor.guardrails.action_models.get(action)
        return (action_model is None
                or action not in self.monitor.available_actions_by_agent.get(self.current_agent, set())
                or action_model.from_state != self.monitor.current_state
                or not self.monitor.current_facts.satisfies(action_model.required_facts))

    def execute(self, action: str, handler: Callable[[], dict[str, Any]]) -> ToolResult:
        pending_result = self.pending_results.pop(action, None)
        if pending_result is None:
            raise RuntimeError(f"Tool {action!r} was called without the AgentGuard callback.")
        result, trace_violation = pending_result
        if not result.allowed:
            response = {"guardrail_blocked": True, "reason": result.reason}
            case_store.record({"agent": self.current_agent, "action": action, "allowed": False,
                               "reason": result.reason, "result": response})
            return ToolResult(type="data", values=[response], model_output=response)
        response = handler()
        observed_facts = response.pop("facts", {})
        if self.monitor is None:
            raise RuntimeError("Tool gateway has not been configured.")
        self.monitor.observe(observed_facts)
        case_store.record({"agent": self.current_agent, "action": action, "allowed": True, "trace_violation": trace_violation,
                           "facts": observed_facts, "result": response})
        return ToolResult(type="data", values=[response], model_output=response)


tool_gateway = ToolGateway()
