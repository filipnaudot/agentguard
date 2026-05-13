# AgentGuard

AgentGuard is a Python package for synthesizing and monitoring finite-state guardrails for autonomous agents in process-oriented systems.

The project is intended to model process specifications, synthesize behavioral guardrails from them, and monitor runtime events against those guardrails.

## Demo Setup

The current demo uses `autom8` for agent orchestration and `agentguard` for guardrail synthesis and runtime monitoring.

- `examples/agent_config.yaml` defines the agent model, system prompts, and tool access for `autom8`.
- `examples/tools.py` defines the custom tool functions exposed to those agents.
- `examples/guardrail_config.yaml` defines the process states, actions, rules, and per-agent allowed actions used by `agentguard`.
- `playground.py` loads the `autom8` agent config and the `agentguard` process spec separately.

Install the project in editable mode:

```bash
pip install -e .
```

Run the demo:

```bash
python playground.py
```

## Intended API

```python
from agentguard import TraceMonitor, load_spec, synthesize_guardrails

spec = load_spec("examples/guardrail_config.yaml")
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

## Config Split

There are two YAML files on purpose.

- `examples/agent_config.yaml` is runtime agent configuration for `autom8`.
  It contains system prompts, model settings, and tool names.
- `examples/guardrail_config.yaml` is the guardrail specification for `agentguard`.
  It contains the workflow, rules, and agent action permissions used for synthesis and monitoring.

## TODO
- [ ] Make agent goals affect behavior.
  `agents[*].goals` are stored in the spec, but they are not yet used in synthesis or monitoring.
  Agents are therefore not yet modeled as goal-directed decision makers and are currently only permission-filtered actors.
- [ ] Introduce an explicit notion of strategy.
  A strategy is not just "which actions are allowed now"; it describes how an agent acts across possible future situations.
  The current code computes admissible actions per current situation, but it does not reason about future contingencies, plans, or policy guarantees.
- [ ] Model assumptions about other agents.
  The paper framing is multi-agent and strategic.
  In the current implementation, one agent's admissibility does not depend on explicit assumptions about what other agents may or will do beyond the current state and fact snapshot.
- [ ] Move from action-level guardrails to strategy-level guardrails.
  Right now the guardrail is effectively: "In this current situation, these actions are allowed."
  That is runtime action filtering, not a representation of which complete strategies are organization-compliant.
- [ ] Expand the environment model.
  Facts are boolean only, and rules currently collapse into flat fact requirements.
  Time, obligations, commitments, eventuality, fairness, and richer process semantics are not yet modeled.



## Paper Mapping
- Process rules `Γ` map to `spec`, specifically `states`, `actions`, `rules`, `process.initial_state`, and `process.initial_facts`.
- Agent goals `G_i` map to `spec.agents[*].goals`.
- Action spaces `A_i` map to `spec.agents[*].available_actions`.
- The guardrail synthesizer maps to `synthesize_guardrails(spec)`.
- Synthesized guardrails `Σ_i` map to `guardrails`, currently represented as per-agent maps from `(state, facts)` to admissible actions.
- Runtime monitoring maps to `TraceMonitor`.
- The live event stream or observed history maps to repeated calls to `monitor.process(...)`.
- Trace-level monitoring is currently approximated by checking that the executed sequence respects state transitions and preconditions.
- Strategy-level monitoring is not really implemented yet; the current code performs action-level admissibility checking, not full strategy-membership checking.

## Overview of YAML Config File
- The `actions` section defines a finite-state workflow. Each action is a labeled transition from one process state to another.
- `from` identifies the process state in which an action may be taken.
- `to` identifies the next process state after that action is taken.
- `preconditions` are boolean guards that must be satisfied for the action to be admissible.
- `effects` are boolean fact updates that are applied after the action is accepted.
- At runtime, an action is allowed only if the acting agent may perform it, the current process state matches `from`, and the current facts satisfy the action's required facts.
- If an action is allowed, the monitor moves the process to `to` and then applies the action's `effects`.
- Because of that, the effective runtime state is not only the named process state. It is the pair `(process_state, facts)`.
- This makes the model closer to a finite-state machine with guarded transitions and boolean side effects than to a plain finite-state automaton over states alone.
