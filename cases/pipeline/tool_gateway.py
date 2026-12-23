from __future__ import annotations

from collections.abc import Callable
from typing import Any

from autom8 import ToolResult

from agentguard.guardrails import GuardrailSet, StrategyEvent
from agentguard.runtime import ProcessResult, TraceMonitor

from cases.pipeline.case_store import case_store


class ToolGateway:
    def __init__(self) -> None:
        self.current_agent = ""
        self.monitor: TraceMonitor | None = None
        self.enforce_guardrails = True
        self.strategy_state: int | None = None
        self.strategy_transition_index: dict[tuple[int, StrategyEvent], int] = {}
        self.pending_results: dict[str, tuple[ProcessResult, bool, bool | None, int | None]] = {}

    def configure(self,
                  monitor: TraceMonitor,
                  *,
                  enforce_guardrails: bool,
                  strategy_guardrails: GuardrailSet | None = None) -> None:
        self.monitor = monitor
        self.enforce_guardrails = enforce_guardrails
        self.pending_results = {}
        strategy_guardrail = (strategy_guardrails or monitor.guardrails).strategy_guardrail
        self.strategy_state = None if strategy_guardrail is None else strategy_guardrail.initial_state
        self.strategy_transition_index = {} if strategy_guardrail is None else {
            (transition.source_state, transition.event): transition.target_state for transition in strategy_guardrail.transitions}

    def on_tool_call(self, tool_name: str, tool_arguments: dict[str, Any]) -> None:
        if self.monitor is None:
            raise RuntimeError("Tool gateway has not been configured.")
        runtime_update = {"agent": self.current_agent, "action": tool_name, "facts": {}}
        locally_invalid = self._trace_violation(tool_name)
        strategy_incompatible = None
        next_strategy_state = None
        if self.strategy_state is not None:
            strategy_event = StrategyEvent(agent_id=self.current_agent, action_id=tool_name,
                                           process_state=self.monitor.current_state, fact_valuation=self.monitor.current_facts)
            next_strategy_state = self.strategy_transition_index.get((self.strategy_state, strategy_event))
            strategy_incompatible = not locally_invalid and next_strategy_state is None
        trace_violation = not self.enforce_guardrails and locally_invalid
        result = self.monitor.process(runtime_update) if self.enforce_guardrails else self.monitor.process_unchecked(runtime_update)
        self.pending_results[tool_name] = result, trace_violation, strategy_incompatible, next_strategy_state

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
        result, trace_violation, strategy_incompatible, next_strategy_state = pending_result
        if not result.allowed:
            response = {"guardrail_blocked": True, "reason": result.reason}
            case_store.record({"agent": self.current_agent, "action": action, "allowed": False,
                               "reason": result.reason, "strategy_incompatible": strategy_incompatible, "result": response})
            return ToolResult(type="data", values=[response], model_output=response)
        response = handler()
        observed_facts = response.pop("facts", {})
        if self.monitor is None:
            raise RuntimeError("Tool gateway has not been configured.")
        self.monitor.observe(observed_facts)
        # An executed departure ends the comparison; blocked proposals leave the retained history intact.
        self.strategy_state = next_strategy_state
        case_store.record({"agent": self.current_agent, "action": action, "allowed": True, "trace_violation": trace_violation,
                           "strategy_incompatible": strategy_incompatible, "facts": observed_facts, "result": response})
        return ToolResult(type="data", values=[response], model_output=response)


tool_gateway = ToolGateway()
