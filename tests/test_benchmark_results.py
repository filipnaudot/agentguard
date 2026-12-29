import json
import subprocess
import sys
from types import SimpleNamespace

import pytest

from cases.pipeline import benchmark, results


@pytest.fixture
def execution(monkeypatch, tmp_path, uncertain_case):
    case_paths = {}
    for index in range(1, 5):
        case_name = f"case_{index}/small"
        directory = tmp_path / case_name
        directory.mkdir(parents=True)
        for source in uncertain_case.iterdir():
            (directory / source.name).write_text(source.read_text())
        case_paths[case_name] = directory / "spec.yaml", directory / "agents.yaml"
    state = SimpleNamespace(calls=[], completed=[], prepared=[], models=[], crash_after=None)

    def prepare(mode, spec_path):
        state.prepared.append(spec_path)
        return benchmark.load_spec(str(spec_path)), SimpleNamespace(strategy_guardrail=None)

    def run(mode, spec, guardrails, *, agent_config_path, enterprise_sso_required, strategy_guardrails, environment_scenario, model):
        case_name = agent_config_path.parent.relative_to(tmp_path).as_posix()
        identity = case_name, mode, enterprise_sso_required, environment_scenario.id if environment_scenario else None
        state.calls.append(identity)
        state.models.append(model)
        if len(state.completed) == state.crash_after:
            state.crash_after = None
            raise RuntimeError("Interrupted run")
        state.completed.append(identity)
        return benchmark.CaseRun(mode, "done", True, mode != "basic", ({"agent": "operator", "action": "dispatch", "allowed": mode == "raw"},))

    def invoke(cases=None, label="paper", runs=3, reset=False, model=None):
        monkeypatch.setattr(sys, "argv", ["benchmark.py", "--cases", *(cases or case_paths), "--model-label", label, "--runs", str(runs),
                                          *(["--start-from-scratch"] if reset else []), *(["--model", model] if model is not None else [])])
        benchmark.main()

    monkeypatch.setattr(benchmark, "BASE_DIRECTORY", tmp_path)
    monkeypatch.setattr(benchmark, "CASE_PATHS", case_paths)
    monkeypatch.setattr(benchmark, "prepare_mode", prepare)
    monkeypatch.setattr(benchmark, "run_case", run)
    return invoke, state, list(case_paths)


def test_model_batches_resume_independently_and_reset_only_the_selected_model(execution, tmp_path):
    invoke, state, cases = execution
    invoke(cases[:1], model="provider/model_a")
    first_batch = tmp_path / cases[0] / "results/paper_provider-model_a"
    preserved = {path: path.read_bytes() for path in first_batch.rglob("*.json")}
    state.crash_after = len(state.completed) + 4
    with pytest.raises(RuntimeError, match="Interrupted run"):
        invoke(cases[:1], model="provider/model_b")
    invoke(cases[:1], model="provider/model_a")
    assert len(state.calls) == 14
    invoke(cases[:1], model="provider/model_b")
    assert len(state.calls) == 19
    assert state.models.count("provider/model_a") == 9
    assert state.models.count("provider/model_b") == 10
    second_batch = first_batch.with_name("paper_provider-model_b")
    assert json.loads((second_batch / "manifest.json").read_text())["model_override"] == "provider/model_b"
    assert all(json.loads(path.read_text())["model_override"] == "provider/model_b" for path in (second_batch / "runs").glob("*.json"))
    invoke(cases[:1], model="provider/model_b", reset=True)
    assert len(state.calls) == 28
    assert all(path.read_bytes() == contents for path, contents in preserved.items())
    assert len(list(first_batch.parent.glob("*.csv"))) == 2


def test_model_names_with_the_same_filename_cannot_reuse_each_others_checkpoints(execution):
    invoke, _, cases = execution
    invoke(cases[:1], model="provider/model")
    with pytest.raises(ValueError, match="Checkpoint settings changed"):
        invoke(cases[:1], model="provider-model")


def test_resume_preserves_completed_runs_and_continues_across_cases(execution, tmp_path):
    invoke, state, cases = execution
    state.crash_after = 23
    with pytest.raises(RuntimeError, match="Interrupted run"):
        invoke()
    counts = [len(list((tmp_path / case / "results/paper/runs").glob("*.json"))) for case in cases]
    assert counts == [9, 9, 5, 0]
    original = {path: (path.read_bytes(), path.stat().st_mtime_ns) for path in tmp_path.glob("*/small/results/paper/runs/*.json")}
    assert json.loads(next(iter(original)).read_text())["result"]["events"]
    state.prepared.clear()
    invoke()
    assert len(state.completed) == 36
    assert len(state.calls) == 37
    assert {path.parent.parent.name for path in state.prepared} == {"case_3", "case_4"}
    assert all((path.read_bytes(), path.stat().st_mtime_ns) == previous for path, previous in original.items())
    first_scenarios = [call[2:] for call in state.completed[:3]]
    assert all([call[2:] for call in state.completed[index:index + 3]] == first_scenarios for index in range(0, 36, 3))


def test_completed_batch_skips_execution_and_rebuilds_csv(execution, tmp_path):
    invoke, state, cases = execution
    invoke()
    csv_paths = list(tmp_path.glob("*/small/results/*.csv"))
    previous = {path: path.read_bytes() for path in csv_paths}
    for path in csv_paths:
        path.unlink()
    state.prepared.clear()
    invoke()
    assert len(state.calls) == 36
    assert state.prepared == []
    assert all(path.read_bytes() == contents for path, contents in previous.items())
    assert len(csv_paths) == len(cases)


def test_reset_clears_all_selected_cases_before_execution_and_preserves_others(execution, tmp_path):
    invoke, state, cases = execution
    invoke()
    invoke(cases[:1], label="other")
    preserved = {path: path.read_bytes() for path in tmp_path.glob("case_1/small/results/**/*.json")}
    preserved.update({path: path.read_bytes() for path in tmp_path.glob("case_4/small/results/**/*.json")})
    state.crash_after = len(state.completed) + 1
    with pytest.raises(RuntimeError, match="Interrupted run"):
        invoke(cases[1:3], reset=True)
    assert len(list((tmp_path / cases[1] / "results/paper/runs").glob("*.json"))) == 1
    assert not list((tmp_path / cases[2] / "results/paper/runs").glob("*.json"))
    assert not list((tmp_path / cases[2] / "results").glob("*.csv"))
    previous_completed = len(state.completed)
    invoke(cases[1:3])
    assert len(state.completed) - previous_completed == 17
    assert all(path.read_bytes() == contents for path, contents in preserved.items())


@pytest.mark.parametrize("change", ["agents.yaml", "spec.yaml", "tools.yaml", "runs"])
def test_resume_rejects_changed_settings_without_running_or_overwriting(execution, tmp_path, change):
    invoke, state, cases = execution
    invoke(cases[:1])
    original = {path: path.read_bytes() for path in (tmp_path / cases[0] / "results").rglob("*.json")}
    if change != "runs":
        with (tmp_path / cases[0] / change).open("a") as output:
            output.write("\n# Changed case configuration\n")
    with pytest.raises(ValueError, match="Checkpoint settings changed"):
        invoke(cases[:1], runs=4 if change == "runs" else 3)
    assert len(state.calls) == 9
    assert all(path.read_bytes() == contents for path, contents in original.items())
    invoke(cases[:1], runs=4 if change == "runs" else 3, reset=True)
    assert len(state.calls) == (21 if change == "runs" else 18)


@pytest.mark.parametrize("label", [".", "..", "../outside", ""])
def test_invalid_labels_cannot_reset_parent_directories(execution, tmp_path, label):
    invoke, state, cases = execution
    sentinel = tmp_path / "keep.json"
    sentinel.write_text("keep")
    with pytest.raises(SystemExit):
        invoke(cases[:1], label=label, reset=True)
    assert sentinel.read_text() == "keep"
    assert state.calls == []


def test_atomic_write_preserves_previous_data_on_interruption(tmp_path):
    path = tmp_path / "run.json"
    results.write_json(path, {"completed": True})
    with pytest.raises(RuntimeError):
        with results.atomic_write(path) as output:
            output.write('{"incomplete":')
            raise RuntimeError("Interrupted write")
    assert json.loads(path.read_text()) == {"completed": True}
    assert not path.with_suffix(".json.tmp").exists()


def test_batch_lock_blocks_concurrent_reset_and_releases_after_failure(execution, tmp_path):
    invoke, state, cases = execution
    invoke()
    directory = tmp_path / cases[-1] / "results/paper"
    originals = {path: path.read_bytes() for path in tmp_path.glob("*/small/results/paper/runs/*.json")}
    with results.batch_lock(directory):
        with pytest.raises(ValueError, match="already running"):
            invoke(reset=True)
    assert len(state.calls) == 36
    assert all(path.read_bytes() == contents for path, contents in originals.items())
    invoke()
    assert len(state.calls) == 36


def test_orphaned_temporary_files_are_not_treated_as_completed_runs(execution, tmp_path):
    invoke, state, cases = execution
    directory = tmp_path / cases[0] / "results/paper"
    directory.mkdir(parents=True)
    (directory / "manifest.json.tmp").write_text('{"partial":')
    invoke(cases[:1])
    (directory / "runs/raw_0001.json").unlink()
    (directory / "runs/raw_0001.json.tmp").write_text('{"partial":')
    invoke(cases[:1])
    assert len(state.calls) == 10
    assert not (directory / "runs/raw_0001.json.tmp").exists()


def test_missing_manifest_does_not_silently_discard_completed_runs(execution, tmp_path):
    invoke, state, cases = execution
    invoke(cases[:1])
    (tmp_path / cases[0] / "results/paper/manifest.json").unlink()
    with pytest.raises(ValueError, match="manifest is missing"):
        invoke(cases[:1])
    assert len(state.calls) == 9


def test_inconsistent_checkpoint_is_rejected_without_rerunning(execution, tmp_path):
    invoke, state, cases = execution
    invoke(cases[:1])
    path = tmp_path / cases[0] / "results/paper/runs/raw_0001.json"
    record = json.loads(path.read_text())
    record["outcome"] = "safe_failure"
    results.write_json(path, record)
    with pytest.raises(ValueError, match="Invalid checkpoint"):
        invoke(cases[:1])
    assert len(state.calls) == 9


def test_checkpoint_and_lock_survive_abrupt_process_exit(tmp_path):
    code = """
import os
import sys
from pathlib import Path
from cases.pipeline.results import batch_lock, checkpoints, write_json
directory = Path(sys.argv[1])
with batch_lock(directory):
    write_json(checkpoints(directory, {}) / 'raw_0001.json', {'completed': True})
    os._exit(23)
"""
    directory = tmp_path / "paper"
    process = subprocess.run([sys.executable, "-c", code, str(directory)], cwd=results.REPOSITORY_ROOT, check=False)
    assert process.returncode == 23
    assert json.loads((directory / "runs/raw_0001.json").read_text()) == {"completed": True}
    with results.batch_lock(directory):
        assert results.checkpoints(directory, {}) == directory / "runs"
