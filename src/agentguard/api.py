"""Public API helpers for loading specifications and synthesizing guardrails."""

from typing import Any


def load_spec(path: str) -> dict[str, Any]:
    raise NotImplementedError("load_spec is not implemented yet.")


def synthesize_guardrails(spec: object) -> object:
    raise NotImplementedError("synthesize_guardrails is not implemented yet.")
