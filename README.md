# AgentGuard

[![Tests](https://github.com/filipnaudot/agentguard/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/filipnaudot/agentguard/actions/workflows/tests.yml)

Academic benchmarks comparing Informal, Trace, and Strategy guardrails for agent workflows.

Set up and run tests from the repository root:

```bash
python3 -c "import venv; venv.create('.venv', with_pip=True)"
source .venv/bin/activate
pip install -e '.[dev,benchmark]'

pytest
```

For LLM runs, put your provider credentials in the repository root's `.env` (for example, `OPENAI_API_KEY=...`). Run from `cases/pipeline`:
Choose the execution model in each case's `agents.yaml`.

```bash
cd cases/pipeline
python benchmark.py --cases release/medium --runs 20
python benchmark_synthesis.py --cases onboarding/small onboarding/medium onboarding/large --runs 10
```

[Abstract benchmark, no API key](cases/synthetic/README.md) · [Cases and generation commands](cases/README.md) · [Release](cases/release/medium/README.md) · [Best-effort restoration](cases/restoration/medium/README.md)

The installable `agentguard` package remains in `src/agentguard`; benchmark scripts live in `cases`.

## Acknowledgments

This work was partially supported by the Wallenberg AI, Autonomous Systems and Software Program (WASP) funded by the Knut and Alice Wallenberg Foundation; Umeå University; and SAP.

<a href="https://www.sap.com/"><img src="docs/assets/sap.svg" alt="SAP" height="60"></a>
&nbsp;&nbsp;&nbsp;&nbsp;
<a href="https://wasp-sweden.org/"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/wasp-dark.svg"><img src="docs/assets/wasp-light.svg" alt="WASP" width="280"></picture></a>
&nbsp;&nbsp;&nbsp;&nbsp;
<a href="https://www.umu.se/en/"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/umea-university-dark.svg"><img src="docs/assets/umea-university-light.svg" alt="Umeå University" height="60"></picture></a>
