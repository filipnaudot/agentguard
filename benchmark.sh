#!/usr/bin/env bash
set -e
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
source .venv/bin/activate

# --- REPLACE ---
python cases/pipeline/benchmark.py --cases invoice_exception_resolution_winning/large customer_return_refund_best_effort/large coffee_shop_order_winning/medium --runs 50 "$@"
# -----------------
