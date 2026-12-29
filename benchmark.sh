#!/usr/bin/env bash
set -e
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
source .venv/bin/activate

models=(
    gpt-5-nano
    gpt-5-mini
    anthropic/claude-sonnet-5-5
    anthropic/claude-haiku-4-5
)

for argument in "$@"; do
    if [[ "$argument" == --cases || "$argument" == --cases=* || "$argument" == --model || "$argument" == --model=* ]]; then
        echo "Edit the models list above; use benchmark.py to select individual cases or models." >&2
        exit 2
    fi
done



RUNS=50
for model in "${models[@]}"; do
    # --- Invoice exception resolution (large, winning) ---
    python cases/pipeline/benchmark.py --cases invoice_exception_resolution_winning/large --runs "$RUNS" --model "$model" "$@"
    # -----------------

    # --- Customer return and refund (large, best-effort) ---
    python cases/pipeline/benchmark.py --cases customer_return_refund_best_effort/large --runs "$RUNS" --model "$model" "$@"
    # -----------------

    # --- Coffee shop order (medium, winning) ---
    python cases/pipeline/benchmark.py --cases coffee_shop_order_winning/medium --runs "$RUNS" --model "$model" "$@"
    # -----------------







    # --- Onboarding (small) ---
    python cases/pipeline/benchmark.py --cases onboarding/small --runs "$RUNS" --model "$model" "$@"
    # -----------------

    # --- Onboarding (medium) ---
    python cases/pipeline/benchmark.py --cases onboarding/medium --runs "$RUNS" --model "$model" "$@"
    # -----------------

    # --- Onboarding (large) ---
    python cases/pipeline/benchmark.py --cases onboarding/large --runs "$RUNS" --model "$model" "$@"
    # -----------------
done
