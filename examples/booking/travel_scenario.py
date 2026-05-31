from pathlib import Path
from typing import Any

import yaml


SCENARIO_PATH = Path(__file__).with_name("booking_guardrail_config.yaml")


def load_demo() -> dict[str, Any]:
    with SCENARIO_PATH.open("r", encoding="utf-8") as handle:
        config = yaml.safe_load(handle)
    return config["demo"]


DEMO = load_demo()
