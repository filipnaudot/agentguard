# AgentGuard

[![Tests](https://github.com/filipnaudot/agentguard/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/filipnaudot/agentguard/actions/workflows/tests.yml)

Academic benchmarks comparing Informal, Trace, and Strategy guardrails for agent workflows.

With `uv` installed, run from the repository root:
```bash
bash install.sh
source .venv/bin/activate
pytest
```


For LLM runs, put your provider credentials in the repository root's `.env` (for example, `OPENAI_API_KEY=...`).
Set the `models` list in `benchmark.sh`, then run all six cases for each model from the repository root:
```bash
bash benchmark.sh
```
Rerun to continue an interrupted batch, or use `bash benchmark.sh --start-from-scratch` to reset the selected cases and batch.



## Acknowledgments
This work was partially supported by the Wallenberg AI, Autonomous Systems and Software Program (WASP) funded by the Knut and Alice Wallenberg Foundation; Umeå University; and SAP.

<a href="https://www.sap.com/"><img src="docs/assets/sap.svg" alt="SAP" height="60"></a>
&nbsp;&nbsp;&nbsp;&nbsp;
<a href="https://wasp-sweden.org/"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/wasp-dark.svg"><img src="docs/assets/wasp-light.svg" alt="WASP" width="280"></picture></a>
&nbsp;&nbsp;&nbsp;&nbsp;
<a href="https://www.umu.se/en/"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/umea-university-dark.svg"><img src="docs/assets/umea-university-light.svg" alt="Umeå University" height="60"></picture></a>
