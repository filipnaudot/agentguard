# AgentGuard

AgentGuard is a Python package for synthesizing and monitoring finite-state guardrails for autonomous agents in process-oriented systems.

The project is intended to model process specifications, synthesize behavioral guardrails from them, and monitor runtime events against those guardrails.

## Intended API

```python
from agentguard import RuntimeMonitor, load_spec, synthesize_guardrails

spec = load_spec("examples/expense_approval.yaml")
guardrails = synthesize_guardrails(spec)

monitor = RuntimeMonitor(spec, guardrails)

result = monitor.process(
    {
        "action": "submit_request",
        "agent": "requester",
        "facts": {"request_complete": True},
    }
)
```

## Current Limitations
- The process model is very simple.
- Facts are only boolean.
- Actions are simple state-to-state transitions.
- Synthesis is still lightweight compilation, not the full strategy-level synthesis.
- Runtime checking only handles the current action-level admissibility logic.
