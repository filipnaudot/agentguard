# AgentGuard

[![Tests](https://github.com/filipnaudot/agentguard/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/filipnaudot/agentguard/actions/workflows/tests.yml)

Academic benchmarks comparing Informal, Trace, and Strategy guardrails for agent workflows.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev,benchmark]'

# No API key needed
python -m cases.synthetic.benchmark --sizes 5 8 11 --runs 200
python -m pytest
```

For LLM runs, put your provider credentials in `.env` (for example, `OPENAI_API_KEY=...`).
Choose the execution model in each case's `agents.yaml`.

```bash
python -m cases.pipeline.benchmark --cases release/medium --runs 20
python -m cases.pipeline.benchmark_synthesis --cases onboarding/small onboarding/medium onboarding/large --runs 10
```

[Cases and generation commands](cases/README.md) · [Release](cases/release/medium/README.md) · [Best-effort restoration](cases/restoration/medium/README.md)

The installable `agentguard` package remains in `src/agentguard`; benchmark scripts live in `cases`.

## Acknowledgments

This work was partially supported by the Wallenberg AI, Autonomous Systems and Software Program (WASP) funded by the Knut and Alice Wallenberg Foundation; Umeå University; and SAP.

<a href="https://www.sap.com/"><img src="docs/assets/sap.svg" alt="SAP" height="60"></a>
&nbsp;&nbsp;&nbsp;&nbsp;
<a href="https://wasp-sweden.org/"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/wasp-dark.svg"><img src="docs/assets/wasp-light.svg" alt="WASP" width="280"></picture></a>
&nbsp;&nbsp;&nbsp;&nbsp;
<a href="https://www.umu.se/en/"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/umea-university-dark.svg"><img src="docs/assets/umea-university-light.svg" alt="Umeå University" height="60"></picture></a>
