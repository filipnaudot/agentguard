# Booking Example

This example shows a small multi-agent travel-booking workflow where an LLM-based booking agent hands off a draft to a rule-based assessment agent before continuing. The point of the demo is to show how `agentguard` can evaluate whether the resulting end-to-end trace followed the intended process.

`booking_guardrail_config.yaml` is the canonical overview of the demo. Its `demo` section contains the simulated request and external responses. Its `process`, `actions`, and `agents` sections define the guardrail model.

Tools in this example emit observed facts only when they directly observe or cause them. Deterministic workflow bookkeeping, such as resetting draft assessment flags after a new draft, stays in `booking_guardrail_config.yaml` as action effects.

To run it, first change into `examples/booking` and then run `python playground.py`. The example currently assumes your working directory is `examples/booking` when you start the playground.
