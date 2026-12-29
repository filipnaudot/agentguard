"""Atomic run checkpoints and compatibility checks for benchmark batches."""

import fcntl
import json
import os
import shutil
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


@contextmanager
def atomic_write(path: Path):
    temporary = path.with_suffix(path.suffix + ".tmp")
    try:
        with temporary.open("w", encoding="utf-8", newline="") as output:
            yield output
            output.flush()
            os.fsync(output.fileno())
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def write_json(path: Path, value: dict) -> None:
    with atomic_write(path) as output:
        json.dump(value, output, indent=2, ensure_ascii=False)
        output.write("\n")


def batch_manifest(spec_path: Path, agent_path: Path, modes: tuple[str, ...], schedule: list, model: str | None = None) -> dict:
    case_sources = [spec_path, agent_path, *spec_path.parent.glob("tools.yaml"), *spec_path.parent.parent.glob("*.py")]
    code_sources = [Path(__file__).with_name(name) for name in ("benchmark.py", "planner.py", "results.py", "case_config.py",
                                                             "case_store.py", "tool_gateway.py")]
    code_sources += [*REPOSITORY_ROOT.joinpath("src/agentguard").glob("*.py"), REPOSITORY_ROOT / "uv.lock"]
    return {"version": 1, "modes": list(modes), "model_override": model,
            "case": {os.path.relpath(path, spec_path.parent): path.read_text(encoding="utf-8") for path in sorted(case_sources)},
            "code": {os.path.relpath(path, REPOSITORY_ROOT): sha256(path.read_bytes()).hexdigest() for path in sorted(code_sources)},
            "schedule": [{"environment": scenario.model_dump(mode="json") if scenario else None, "enterprise_sso_required": index % 2 == 0}
                         for index, scenario in enumerate(schedule)]}


@contextmanager
def batch_lock(directory: Path):
    directory.parent.mkdir(parents=True, exist_ok=True)
    with (directory.parent / f".{directory.name}.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise ValueError(f"Benchmark batch is already running: {directory}") from error
        yield


def checkpoints(directory: Path, manifest: dict, start_from_scratch: bool = False) -> Path:
    if start_from_scratch and directory.exists():
        shutil.rmtree(directory)
    directory.mkdir(exist_ok=True)
    manifest_path = directory / "manifest.json"
    if manifest_path.exists():
        if json.loads(manifest_path.read_text(encoding="utf-8")) != manifest:
            raise ValueError(f"Checkpoint settings changed: {directory}. Use a new --model-label or --start-from-scratch.")
    else:
        if any(path.suffix != ".tmp" for path in directory.iterdir()):
            raise ValueError(f"Checkpoint manifest is missing: {directory}. Use --start-from-scratch.")
        write_json(manifest_path, manifest)
    run_directory = directory / "runs"
    run_directory.mkdir(exist_ok=True)
    return run_directory
