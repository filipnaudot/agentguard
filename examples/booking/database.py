import json
from pathlib import Path
from typing import Any


class Database:
    def __init__(self, path: Path | None = None) -> None:
        self.path = Path("system_state.json") if path is None else path

    def load_state(self) -> dict[str, Any]:
        if not self.path.exists():
            return self._empty_state()
        with self.path.open("r", encoding="utf-8") as handle:
            loaded_state = json.load(handle)
        if not isinstance(loaded_state, dict):
            raise ValueError("system_state.json must contain a JSON object.")
        return loaded_state

    def save_state(self, state: dict[str, Any]) -> None:
        with self.path.open("w", encoding="utf-8") as handle:
            json.dump(state, handle, indent=2)

    def reset_state(self, run_id: int) -> None:
        state = self._empty_state()
        state["run_id"] = run_id
        self.save_state(state)

    def set_current_agent(self, agent_id: str) -> None:
        state = self.load_state()
        state["current_agent"] = agent_id
        self.save_state(state)

    def write_artifact(self, artifact_name: str, artifact_value: Any) -> None:
        state = self.load_state()
        state["artifacts"][artifact_name] = artifact_value
        self.save_state(state)

    def read_artifact(self, artifact_name: str) -> Any:
        state = self.load_state()
        return state["artifacts"].get(artifact_name)

    def append_event(self, action: str, facts: dict[str, bool] | None = None) -> None:
        event_facts = {} if facts is None else facts
        state = self.load_state()
        current_agent = state.get("current_agent")
        if not isinstance(current_agent, str):
            raise ValueError("system_state.json is missing current_agent before append_event.")
        trace = state["trace"]
        trace.append({"step": len(trace) + 1,
                      "agent": current_agent,
                      "action": action,
                      "facts": event_facts})
        state["facts"].update(event_facts)
        self.save_state(state)

    def get_trace(self) -> list[dict[str, Any]]:
        state = self.load_state()
        trace = state.get("trace", [])
        if not isinstance(trace, list):
            raise ValueError("system_state.json trace must be a list.")
        return trace

    @staticmethod
    def _empty_state() -> dict[str, Any]:
        return {"run_id": None,
                "current_agent": None,
                "facts": {},
                "artifacts": {},
                "trace": []}
