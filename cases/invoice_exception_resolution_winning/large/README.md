# Missing Receipt Invoice

Accounts Payable, Procurement, and Goods Receiving must resolve an invoice blocked by missing receipt evidence and then pay either the original or corrected amount exactly once, while avoiding closure and reissue choices that strand the case.

Run from `cases/pipeline`:

```bash
python benchmark.py --cases invoice_exception_resolution_winning/large --runs 20
python render_guardrail_html.py ../invoice_exception_resolution_winning/large/spec.yaml ../invoice_exception_resolution_winning/large/graph.html
```

<!-- static-validation:start -->
| Check | Result |
| --- | --- |
| Static validation | passed |
| Acyclic | True |
| Tool responses | declarative responses checked |
| Reachable states / actions | 25/25 / 35/35 |
| Deadlocks / unsuccessful terminals | 0 / 10 |
| Longest path / step budget | 11 / 21 |
| Winning / retained strategies | 4 / 4 |
| Dominated strategies | 70 |
| Legal choices excluded / early | 30 / 14 |
| Failures | 0; see validation.json |
| LLM judge | pass |
| Judge scores (R/C/I/F) | 2 / 2 / 2 / 2 |
| Judge findings | 0; see judgment.md |
| Acceptance | Accepted |
<!-- static-validation:end -->
