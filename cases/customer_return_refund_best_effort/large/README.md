# Leaking Power Bank Return

Customer service, warehouse inspection, and finance must complete the approved full cash refund for an eligible leaking-power-bank return while balancing photo evidence versus bench inspection, uncertain payout channel behavior, and irreversible disposal choices.

Run from `cases/pipeline`:

```bash
python benchmark.py --cases customer_return_refund_best_effort/large --runs 20
python render_guardrail_html.py ../customer_return_refund_best_effort/large/spec.yaml ../customer_return_refund_best_effort/large/graph.html
```

<!-- static-validation:start -->
| Check | Result |
| --- | --- |
| Static validation | passed |
| Acyclic | True |
| Tool responses | declarative responses checked |
| Reachable states / actions | 34/34 / 45/45 |
| Deadlocks / unsuccessful terminals | 0 / 3 |
| Longest path / step budget | 14 / 26 |
| Winning / retained strategies | 0 / 6 |
| Dominated strategies | 6 |
| Legal choices excluded / early | 6 / 5 |
| Failures | 0; see validation.json |
| LLM judge | pass |
| Judge scores (R/C/I/F) | 2 / 2 / 2 / 2 |
| Judge findings | 0; see judgment.md |
| Acceptance | Accepted |
<!-- static-validation:end -->
