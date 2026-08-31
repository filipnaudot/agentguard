# Vendor Onboarding Example

This two-agent demo compares ordinary action validation with centralized strategic guardrailing.
Procurement receives an urgent but vague request to enable a preferred vendor.
It may select a suitable approved alternative or spend the remaining time pursuing evidence or an exception for the requested vendor.
Compliance controls the eventual approval decision.

Run it from this directory with `python benchmark.py --runs 10`.
The comparison modes are `raw`, `basic`, and `centralized_best_effort`.
Raw mode records calls but does not block them; basic mode performs ordinary action validation.
Every LLM tool call first enters `ToolGateway.on_tool_call`, where AgentGuard checks it before the tool handler runs.
Tool responses carry useful business context; their names and docstrings do not disclose the mock outcome.

Set `synthesis.mode` to `basic` to run ordinary action-level guardrails.
With `centralized_best_effort`, the strategy synthesis only permits actions that preserve a guaranteed joint route to enabling a suitably approved vendor.
The finite synthesizer evaluates complete joint strategies over the declared process state and facts against every environment scenario.
It then compiles the retained ordered histories into a runtime guardrail automaton.

The benchmark reports joint goals reached, safe failures, unsafe goal reaches, incomplete runs, permitted strategically inferior routes, blocked calls, and average tool calls.
