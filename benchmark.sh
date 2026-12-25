#!/usr/bin/env bash
set -e
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
source .venv/bin/activate
python cases/pipeline/benchmark.py --cases release/medium --runs 20
