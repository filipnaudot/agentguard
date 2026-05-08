# AgentGuard

AgentGuard is a Python package for synthesizing and monitoring finite-state guardrails for autonomous agents in process-oriented systems.

The project is intended to model process specifications, synthesize behavioral guardrails from them, and monitor runtime events against those guardrails.

## Intended API

```python
from agentguard import TraceMonitor, load_spec, synthesize_guardrails

spec = load_spec("examples/expense_approval.yaml")
guardrails = synthesize_guardrails(spec)

monitor = TraceMonitor(spec, guardrails)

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



## Paper Mapping
- Process rules `Γ` map to `spec`, specifically `states`, `actions`, `rules`, `process.initial_state`, and `process.initial_facts`.
- Agent goals `G_i` map to `spec.agents[*].goals`.
- Action spaces `A_i` map to `spec.agents[*].available_actions`.
- The guardrail synthesizer maps to `synthesize_guardrails(spec)`.
- Synthesized guardrails `Σ_i` map to `guardrails`, but currently only as local action-admissibility constraints, not full strategy automata.
- Runtime monitoring maps to `TraceMonitor`.
- The live event stream or observed history maps to repeated calls to `monitor.process(...)`.
- Trace-level monitoring is currently approximated by checking that the executed sequence respects state transitions and preconditions.
- Strategy-level monitoring is not really implemented yet; the current code performs action-level admissibility checking, not full strategy-membership checking.
