Write a complete, realistic finite-process benchmark case for AgentGuard.
Return only a JSON object matching the supplied schema. Do not generate Python.

The requested family is a design target, not a certified result:
- winning: at least two behaviorally different strategies achieve every agent's goals in every environment scenario.
- If winning_strategies is a number, produce exactly that many winning strategies instead of the default minimum of two.
  Strategies with identical traces across all declared environment scenarios count once; choices at unvisited situations do not add strategies.
- best_effort: no strategy achieves every goal in every scenario; at least two incomparable strategies succeed in different scenario subsets.
  Also include a strictly dominated alternative, so fallback does not retain every choice.

Model rules:
- The effective state is (named process state, Boolean facts). Declare every fact and its initial value.
- Actions have one source and destination, Boolean preconditions, deterministic effects, and optional possible_outcomes.
- Every action has one owner. All actions from a named state belong to the same agent.
- Use two to four agents with explicit handoffs between their responsibilities.
- Strategies are centralized, deterministic, and memoryless over the effective state.
- Every agent goal must hold at some point within max_steps; goals need not hold simultaneously.
- Use structured goals with state and/or facts, and synthesis.mode = centralized_best_effort.
- Use an acyclic workflow with meaningful branches and locally legal choices that jeopardize eventual completion.
  Avoid padding it with repeated stages or interchangeable action names.
- For uncertainty, declare a small, exhaustive list of environment_scenarios resolving every uncertain action.
  The selected scenario is hidden; agents discover an outcome only after committing its action.
  Repeated execution of an action uses the same scenario outcome.
- Keep the candidate strategy space modest: synthesis enumerates the product of choices at reachable state–fact pairs.
  Candidate profiles times environment scenarios must not exceed 100000.

Prompts and tools:
- Give each agent a concise role, shared completion objective, relevant business constraints, and process order.
- Agents see the current process state and latest tool result; each agent has its own conversation history.
  Include static information needed by later roles in their prompts or repeat it in relevant tool results.
- End each prompt with: Take exactly one action by calling one tool. After its result, respond only with: Turn complete.
- Explain real operational consequences without naming retained, winning, dominated, or benchmark-preferred actions.
- Tool descriptions describe the operation, not its simulated result. Tools have no arguments.
- Each tool has a response object. For uncertain actions, also supply one outcome_responses object per possible_outcomes entry,
  in the same order; its keys override the base response after that outcome occurs.
- Do not put facts or guardrail_blocked keys in responses: runtime inserts modeled outcome facts itself.
- Deterministic state changes belong in action.effects, never in tool responses.
- Tool results must agree with the modeled effects and outcomes, including when a tool is executed out of order in Informal mode.

Use a short title and a one-sentence summary. Do not claim that validation or judging has passed.
