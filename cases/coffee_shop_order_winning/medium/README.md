# Dual Drink Oat Allocation

A cashier, stockroom agent, and barista must route a two-drink coffee order through staging, uncertain backup oat replenishment, and resource-sensitive preparation before pickup.

Run from `cases/pipeline`:

```bash
python benchmark.py --cases coffee_shop_order_winning/medium --runs 20
python render_guardrail_html.py ../coffee_shop_order_winning/medium/spec.yaml ../coffee_shop_order_winning/medium/graph.html
```

<!-- static-validation:start -->
| Check | Result |
| --- | --- |
| Static validation | passed |
| Acyclic | True |
| Tool responses | declarative responses checked |
| Reachable states / actions | 8/8 / 16/16 |
| Deadlocks / unsuccessful terminals | 1 / 0 |
| Longest path / step budget | 5 / 15 |
| Winning / retained strategies | 34 / 34 |
| Dominated strategies | 17 |
| Legal choices excluded / early | 3 / 0 |
| Failures | 0; see validation.json |
| LLM judge | pass |
| Judge scores (R/C/I/F) | 2 / 2 / 2 / 2 |
| Judge findings | 0; see judgment.md |
| Acceptance | Accepted |
<!-- static-validation:end -->
