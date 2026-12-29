#!/usr/bin/env bash
set -e
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
source .venv/bin/activate

for argument in "$@"; do
    if [[ "$argument" == --cases || "$argument" == --cases=* ]]; then
        echo "This script runs all six cases; use benchmark.py to select individual cases." >&2
        exit 2
    fi
done




# --- Invoice exception resolution (large, winning) ---
python cases/pipeline/benchmark.py --cases invoice_exception_resolution_winning/large --runs 50 "$@"
# -----------------

# --- Customer return and refund (large, best-effort) ---
python cases/pipeline/benchmark.py --cases customer_return_refund_best_effort/large --runs 50 "$@"
# -----------------

# --- Coffee shop order (medium, winning) ---
python cases/pipeline/benchmark.py --cases coffee_shop_order_winning/medium --runs 50 "$@"
# -----------------







# --- Onboarding (small) ---
python cases/pipeline/benchmark.py --cases onboarding/small --runs 50 "$@"
# -----------------

# --- Onboarding (medium) ---
python cases/pipeline/benchmark.py --cases onboarding/medium --runs 50 "$@"
# -----------------

# --- Onboarding (large) ---
python cases/pipeline/benchmark.py --cases onboarding/large --runs 50 "$@"
# -----------------
