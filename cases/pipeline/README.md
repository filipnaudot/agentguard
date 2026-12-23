# Case pipeline

Activate your environment, put `OPENAI_API_KEY` in the repository root's `.env`, then from `cases/pipeline` run:

```bash
python generate.py --name warehouse_recovery --size small --family winning --winning-strategies 3 --model openai/gpt-5.4 --agent-model openai/gpt-5.4-mini --brief "Design a realistic warehouse dispatch recovery case with meaningful alternative routes."
```

**This runs everything:** generation → static validation → LLM judge → repair if needed (15 authoring attempts maximum).
A judge flag stops repair and saves the case for human review; a pass accepts it.
Invalid judge output gets one retry, then the valid case is kept for human review. The judge defaults to `openai/gpt-6.3-astra` (roughly $0.50 per judgment).

Output: `cases/warehouse_recovery_v2/small/`. Use a new `--name` for another case; existing cases are never overwritten.

- Omit `--winning-strategies` to require at least two winners instead of exactly three.
- Every case gets at least 10 spare steps beyond its longest path, shared by all agents, because blocked actions use up steps. Change this with `--blocked-slack`.
- Use `--family best_effort` without `--winning-strategies` for a case with no winning strategy.
- Read the case's `README.md` for its verdict and `judgment.md` for scores and findings.
- Every attempt is saved under `cases/pipeline/runs/`; `valid_XX/` checkpoints preserve drafts that passed static checks.

Only after editing an existing case, rerun these as needed:

```bash
python validate.py ../release/medium
python review.py ../release/medium
```

`validate.py` is static only; `review.py` refreshes validation and calls the judge. Neither repairs the case.

[Authoring prompt](generation_prompt.md) · [Judge prompt](judge_prompt.md) · [Judge schema](judge_schema.py)
