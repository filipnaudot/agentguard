# Booking Example

This example shows a small multi-agent travel-booking workflow where an LLM-based booking agent hands off a draft to a rule-based assessment agent before continuing. The point of the demo is to show how `agentguard` can evaluate whether the resulting end-to-end trace followed the intended process.

To run it, first change into `examples/booking` and then run `python playground.py`. The example currently assumes your working directory is `examples/booking` when you start the playground.
