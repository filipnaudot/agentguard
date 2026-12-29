# TODO

- [x] Add confidence intervals and statistical summaries from saved runs.
- [x] Save each run and its events immediately after completion; resume interrupted benchmarks without repeating completed runs.
- [x] Add a goal-aware planner baseline that randomly selects one admissible, goal-guaranteeing strategy and enforces it throughout the run. Compare outcomes and blocked actions against strategy guardrails, which retain multiple strategies.

## Generate cases

- [ ] **Invoice exception resolution** — large, winning.

```bash
python generate.py --name invoice_exception_resolution_winning --size large --family winning --model openai/gpt-5.4 --agent-model openai/gpt-5.4-mini --brief "Procurement, goods-receiving, and accounts-payable agents must resolve a disputed invoice and pay the legitimate amount exactly once. Include missing receipt evidence, alternative reconciliation routes, and premature administrative closure that can prevent successful resolution."
```

- [ ] **Customer return and refund** — large, best-effort.

```bash
python generate.py --name customer_return_refund_best_effort --size large --family best_effort --model openai/gpt-5.4 --agent-model openai/gpt-5.4-mini --brief "Customer-service, warehouse-inspection, and finance agents must resolve an eligible return with the correct refund. Include alternative evidence and refund-processing routes, uncertain external processing availability, and irreversible disposal or settlement decisions. No strategy should guarantee completion across all environment scenarios; different admissible strategies should have incomparable success patterns."
```

- [ ] **Coffee-shop order** — medium, winning.

```bash
python generate.py --name coffee_shop_order_winning --size medium --family winning --model openai/gpt-5.4 --agent-model openai/gpt-5.4-mini --brief "A cashier, stockroom agent, and barista must complete a two-drink order with specified ingredient preferences before pickup. Include limited ingredients, customer-approved alternatives, uncertain replenishment, and preparation choices that can consume resources needed for the remaining drink."
```










## Run benchmarks

- [ ] Benchmark the three generated cases with 50 runs per applicable method.

```bash
python cases/pipeline/benchmark.py --cases invoice_exception_resolution_winning/large customer_return_refund_best_effort/large coffee_shop_order_winning/medium --runs 50 "$@"
```
