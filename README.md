# AgentGuard

AgentGuard combines three components with distinct responsibilities:

- [`autom8`](https://github.com/cleairlabs/autom8) executes the LLM agents and their tools.
- `BeSyft` synthesizes best-effort strategies at design time.
- `AgentGuard` compiles guardrail specifications, invokes BeSyft, and monitors runtime events.

The dependency flow is:

```text
Demo application
├── autom8
└── AgentGuard
    └── BeSyft executable
```

## Demo Setup

The current demo uses `autom8` for agent orchestration and `agentguard` for runtime monitoring.


Install the project in editable mode:

```bash
pip install -e .
```

Examples are available in the `examples` folder.

## Intended API

```python
from agentguard import TraceMonitor, load_spec, synthesize_guardrails

spec = load_spec("config.yaml")
guardrails = synthesize_guardrails(spec)

monitor = TraceMonitor(spec, guardrails)

result = monitor.process(...)
```


## Config Split

There are two YAML files on purpose.

- `examples/booking/booking_agent_config.yaml` is runtime agent configuration for `autom8`.
  It contains system prompts, model settings, and tool names.
- `examples/booking/booking_guardrail_config.yaml` is the guardrail specification for `agentguard`.
  It also contains the booking demo inputs and simulated external responses so the scenario can be reviewed in one place.
  The workflow and agent action permissions are used for synthesis and monitoring.


## Overview of YAML Config File
- The `actions` section defines a finite-state workflow. Each action is a labeled transition from one process state to another.
- The `agents` section defines which actions each agent may perform and which process goals that agent is trying to reach.
- `from` identifies the process state in which an action may be taken.
- `to` identifies the next process state after that action is taken.
- `preconditions` are boolean guards that must be satisfied for the action to be admissible.
- `effects` are boolean fact updates that are applied after the action is accepted.
- At runtime, an action is allowed only if the acting agent may perform it, the current process state matches `from`, and the current facts satisfy the action's required facts.
- If an action is allowed, the monitor moves the process to `to` and then applies the action's `effects`.
- Because of that, the effective runtime state is not only the named process state. It is the pair `(process_state, facts)`.
- This makes the model closer to a finite-state machine with guarded transitions and boolean side effects than to a plain finite-state automaton over states alone.


## Fact Ownership
- Runtime tools may emit `facts` for domain observations or side effects they directly caused.
- The guardrail config owns deterministic process bookkeeping through action `effects`.
- The monitor is intentionally fact-name agnostic.
  It only checks and updates the boolean facts declared by the spec and observed in runtime events.
