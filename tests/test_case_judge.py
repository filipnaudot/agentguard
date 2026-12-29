import json
import sys
from copy import deepcopy
from types import SimpleNamespace

import pytest
from litellm import APIConnectionError
from litellm.types.llms.openai import ResponsesAPIResponse
from pydantic import ValidationError

from cases.pipeline import benchmark, generate, judge, review, validate
from cases.pipeline.case_config import CaseDraft
from cases.pipeline.judge_schema import Judgment


CRITERIA = ["realism", "semantic_consistency", "information_sufficiency", "benchmark_fairness"]


def judgment_data(verdict="pass"):
    data = {"verdict": verdict, "assessments": {criterion: {"score": 2, "motivation": "The stated constraints are consistent."} for criterion in CRITERIA},
            "findings": []}
    if verdict != "pass":
        data["assessments"]["semantic_consistency"]["score"] = 0 if verdict == "repair" else 1
        data["findings"] = [{"criterion": "semantic_consistency", "severity": verdict, "location": "/case/spec/process/case_request",
                             "evidence": "Restore dispatch", "motivation": "The dispatch commitment needs clarification.",
                             "resolution": "State which business commitment the operator must preserve."}]
    return data


@pytest.fixture
def draft():
    actions = [{"id": f"route_{index}", "from": "start", "to": "done", "effects": {"ready": index < 3}} for index in range(8)]
    return CaseDraft.model_validate({"title": "Dispatch", "summary": "Restore dispatch before cutoff.",
                                    "spec": {"process": {"id": "dispatch", "case_request": "Restore dispatch before cutoff.", "initial_state": "start",
                                                          "initial_facts": {"ready": False}, "max_steps": 11},
                                             "states": ["start", "done"], "actions": actions,
                                             "agents": [{"id": "operator", "available_actions": [action["id"] for action in actions],
                                                         "goals": [{"facts": {"ready": True}}]}],
                                             "synthesis": {"mode": "centralized_best_effort"}},
                                    "prompts": {"operator": "Restore dispatch while preserving the approved commitments."},
                                    "tools": {action["id"]: {"description": "Commit to a dispatch route.", "response": {"status": "Committed"}} for action in actions}})


@pytest.fixture
def provider(monkeypatch):
    calls = []
    pending = [judgment_data()]

    def create(**arguments):
        calls.append(deepcopy(arguments))
        value = pending.pop(0) if len(pending) > 1 else pending[0]
        if isinstance(value, Exception):
            raise value
        text, status = value if isinstance(value, tuple) else (json.dumps(value), "completed")
        content = [{"type": "refusal", "refusal": "Refused"}] if text is None else [{"type": "output_text", "text": text, "annotations": []}]
        output = [{"id": "message", "type": "message", "role": "assistant", "status": status, "content": content}]
        if status == "tool_call" and arguments["input"][-1].get("type") != "function_call_output":
            output = [{"id": "call", "call_id": "call", "type": "function_call", "name": "write_file", "arguments": "{}", "status": "completed"}]
        return ResponsesAPIResponse(id="judge-test", created_at=0, status="incomplete" if status == "incomplete" else "completed",
                                    model="gpt-6.3-astra-test", output=output)

    monkeypatch.setattr("autom8.agent.responses", create)
    return calls, pending


def test_autom8_judge_has_no_tools_and_requests_strict_output(draft, provider):
    calls, _ = provider
    analysis = validate.validate_case(draft.spec)
    record = judge.judge_case(draft.model_dump(by_alias=True, mode="json"), analysis)
    assert record["judgment"]["verdict"] == "pass"
    assert len(calls) == 1 and "tools" not in calls[0]
    assert calls[0]["reasoning"] == {"effort": "medium"}
    assert calls[0]["text_format"]["json_schema"]["strict"] is True
    schema = calls[0]["text_format"]["json_schema"]["schema"]
    for definition in [schema, *schema["$defs"].values()]:
        assert definition["additionalProperties"] is False
        assert set(definition["required"]) == set(definition["properties"])
    assert record["response"]["items"][0]["status"] == "completed" and "cost_usd" in record["response"]
    assert "deadlocks are intentional" in record["prompt"]
    assert "not weighted success probabilities" in record["prompt"]
    assert "no tools" in record["prompt"]
    analysis["status"] = "changed_after_review"
    assert record["input"]["static_report"]["status"] == "passed"


@pytest.mark.parametrize("verdict", ["pass", "flag", "repair"])
def test_scores_and_findings_match_all_three_verdicts(verdict):
    judgment = Judgment.model_validate(judgment_data(verdict))
    assert judgment.verdict == verdict


@pytest.mark.parametrize("defect", ["wrong_verdict", "missing_findings", "wrong_score", "extra_field", "boolean_score", "empty_resolution"])
def test_inconsistent_or_unstructured_judgments_are_rejected(defect):
    data = judgment_data("flag")
    if defect == "wrong_verdict":
        data["verdict"] = "pass"
    elif defect == "missing_findings":
        data["findings"] = []
    elif defect == "wrong_score":
        data["assessments"]["semantic_consistency"]["score"] = 2
    elif defect == "extra_field":
        data["freeform_commentary"] = "Maybe fine."
    elif defect == "boolean_score":
        data["assessments"]["realism"]["score"] = True
    else:
        data["findings"][0]["resolution"] = " "
    with pytest.raises(ValidationError):
        Judgment.model_validate_json(json.dumps(data))


@pytest.mark.parametrize("defect", ["location", "evidence", "truncation", "refusal", "tool_call", "invalid_json", "inconsistent_scores", "api_error"])
def test_invalid_judge_executions_never_become_verdicts(draft, provider, defect):
    _, pending = provider
    data = judgment_data("flag")
    if defect == "location":
        data["findings"][0]["location"] = "/case/spec/nonexistent"
    elif defect == "evidence":
        data["findings"][0]["evidence"] = "An invented quote"
    elif defect == "inconsistent_scores":
        data["verdict"] = "pass"
    elif defect == "api_error":
        data = APIConnectionError(message="Connection lost", llm_provider="openai", model="gpt-6.3-astra")
    else:
        data = {"truncation": (json.dumps(judgment_data()), "incomplete"), "refusal": (None, "completed"),
                "tool_call": (json.dumps(judgment_data()), "tool_call"), "invalid_json": ("not JSON", "completed")}[defect]
    pending[:] = [data]
    record = judge.judge_case(draft.model_dump(by_alias=True, mode="json"), validate.validate_case(draft.spec))
    assert record["status"] == "error" and record["judgment"] is None
    assert len(record["attempts"]) == 2
    assert all(attempt["error"] for attempt in record["attempts"])


def configure_generation(draft, monkeypatch, tmp_path):
    calls = []

    def author(**arguments):
        calls.append(deepcopy(arguments))
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=draft.model_dump_json(by_alias=True)), finish_reason="stop")],
                               model_dump=lambda **options: {"content": draft.model_dump_json(by_alias=True)})

    monkeypatch.setattr(generate, "CASE_DIRECTORY", tmp_path)
    monkeypatch.setattr(generate, "completion", author)
    monkeypatch.setattr(generate, "get_model_info", lambda model: {"max_output_tokens": 128000})
    monkeypatch.setattr(sys, "argv", ["generate.py", "--name", "dispatch", "--model", "test/author", "--brief", "Restore dispatch"])
    return calls


def test_zero_score_returns_the_complete_review_to_the_author(draft, monkeypatch, tmp_path, provider):
    _, pending = provider
    pending[:] = [judgment_data("repair"), judgment_data("pass")]
    calls = configure_generation(draft, monkeypatch, tmp_path)
    generate.main()
    assert len(calls) == 2
    feedback = calls[1]["messages"][-1]["content"]
    assert '"assessments"' in feedback and '"findings"' in feedback and "Restore dispatch" in feedback
    record = json.loads((tmp_path / "dispatch/small/generation.json").read_text())
    assert record["status"] == "accepted"
    assert len(record["attempts"]) == 2
    assert record["attempts"][0]["judge"]["judgment"]["verdict"] == "repair"
    assert judge.judgment_status(tmp_path / "dispatch/small")[1] == "Accepted"


def test_one_score_saves_for_human_review_without_repairing(draft, monkeypatch, tmp_path, provider):
    _, pending = provider
    pending[:] = [judgment_data("flag")]
    calls = configure_generation(draft, monkeypatch, tmp_path)
    with pytest.raises(SystemExit) as result:
        generate.main()
    assert result.value.code == 2 and len(calls) == 1
    folder = tmp_path / "dispatch/small"
    assert json.loads((folder / "generation.json").read_text())["status"] == "needs_review"
    assert "| Acceptance | Needs review |" in (folder / "README.md").read_text()
    monkeypatch.setattr(benchmark, "CASE_PATHS", {"dispatch/small": (folder / "spec.yaml", folder / "agents.yaml")})
    assert benchmark.default_cases() == []


def test_judge_errors_preserve_the_case_without_spending_author_repair_attempts(draft, monkeypatch, tmp_path, provider):
    _, pending = provider
    pending[:] = [("invalid JSON", "completed")]
    calls = configure_generation(draft, monkeypatch, tmp_path)
    with pytest.raises(SystemExit) as result:
        generate.main()
    assert result.value.code == 2 and len(calls) == 1
    folder = tmp_path / "dispatch/small"
    assert json.loads((folder / "generation.json").read_text())["status"] == "needs_review"
    assert json.loads((folder / "validation.json").read_text())["status"] == "passed"
    assert judge.judgment_status(folder)[:2] == ("Error", "Needs review")
    assert "judge output could not be validated" in (folder / "judgment.md").read_text()
    assert list((tmp_path / "pipeline/runs").glob("*/valid_01/spec.yaml"))


def test_semantic_repairs_share_the_fifteen_attempt_limit(draft, monkeypatch, tmp_path, provider):
    judge_calls, pending = provider
    pending[:] = [judgment_data("repair")]
    calls = configure_generation(draft, monkeypatch, tmp_path)
    with pytest.raises(SystemExit) as result:
        generate.main()
    assert result.value.code == 1
    assert len(calls) == len(judge_calls) == 15
    assert not (tmp_path / "dispatch").exists()


def test_static_failures_never_call_the_judge(draft, monkeypatch, tmp_path, provider):
    judge_calls, _ = provider
    broken = draft.model_copy(update={"spec": draft.spec.model_copy(update={"process": draft.spec.process.model_copy(update={"max_steps": 0})})})
    calls = configure_generation(broken, monkeypatch, tmp_path)
    with pytest.raises(SystemExit):
        generate.main()
    assert len(calls) == 15 and judge_calls == []


def test_revalidation_keeps_current_judgments_and_invalidates_changed_inputs(draft, monkeypatch, tmp_path, provider):
    configure_generation(draft, monkeypatch, tmp_path)
    generate.main()
    folder = tmp_path / "dispatch/small"
    report = json.loads((folder / "validation.json").read_text())
    validate.save_report(folder, report)
    assert "| Acceptance | Accepted |" in (folder / "README.md").read_text()
    agent_path = folder / "agents.yaml"
    agent_path.write_text(agent_path.read_text() + "\n# Changed after judgment\n")
    validate.save_report(folder, report)
    assert judge.judgment_status(folder)[:2] == ("Stale", "Draft")
    assert "| Acceptance | Draft |" in (folder / "README.md").read_text()


def test_standalone_review_reads_an_existing_case_without_changing_it(draft, monkeypatch, tmp_path, provider):
    configure_generation(draft, monkeypatch, tmp_path)
    generate.main()
    folder = tmp_path / "dispatch/small"
    before = {name: (folder / name).read_bytes() for name in ["spec.yaml", "agents.yaml", "tools.yaml"]}
    monkeypatch.setattr(sys, "argv", ["review.py", str(folder)])
    with pytest.raises(SystemExit) as result:
        review.main()
    assert result.value.code == 0
    assert before == {name: (folder / name).read_bytes() for name in before}
    assert json.loads((folder / "judgment.json").read_text())["judgment"]["verdict"] == "pass"


def test_model_is_not_called_when_standalone_revalidation_fails(draft, monkeypatch, tmp_path, provider):
    calls, _ = provider
    configure_generation(draft, monkeypatch, tmp_path)
    generate.main()
    folder = tmp_path / "dispatch/small"
    spec_path = folder / "spec.yaml"
    spec_path.write_text("invalid specification")
    monkeypatch.setattr(sys, "argv", ["review.py", str(folder)])
    with pytest.raises(SystemExit) as result:
        review.main()
    assert result.value.code == 1 and len(calls) == 1


def test_legacy_review_input_includes_tools_and_shared_case_data():
    folder = validate.CASE_DIRECTORY / "onboarding/medium"
    spec, _ = validate.load_case(folder)
    payload, sources = review.load_review_input(folder, spec)
    assert payload["prompts"] and payload["tools"]
    assert "onboarding/tools.py" in payload["python_sources"]
    assert "pipeline/case_store.py" in payload["python_sources"]
    assert len(sources) == 2


def test_default_selection_excludes_unjudged_generated_cases_but_keeps_legacy_cases(monkeypatch, tmp_path):
    folder = tmp_path / "generated/small"
    folder.mkdir(parents=True)
    (folder / "generation.json").write_text('{}')
    monkeypatch.setattr(benchmark, "CASE_PATHS", {"generated/small": (folder / "spec.yaml", folder / "agents.yaml"),
                                                "legacy/small": (tmp_path / "legacy/spec.yaml", tmp_path / "legacy/agents.yaml")})
    assert benchmark.default_cases() == ["legacy/small"]


def test_a_failed_static_report_cannot_be_overridden_by_a_judge_pass(draft, monkeypatch, tmp_path, provider):
    configure_generation(draft, monkeypatch, tmp_path)
    generate.main()
    folder = tmp_path / "dispatch/small"
    analysis = json.loads((folder / "validation.json").read_text())
    analysis["status"] = "failed"
    analysis["errors"] = ["Changed benchmark requirements."]
    validate.save_report(folder, analysis)
    assert judge.judgment_status(folder)[1] == "Blocked"
    assert "| Acceptance | Blocked |" in (folder / "README.md").read_text()


def test_an_added_declarative_tool_file_invalidates_a_python_case_review(tmp_path):
    folder = tmp_path / "task/small"
    folder.mkdir(parents=True)
    for name in ["spec.yaml", "agents.yaml"]:
        (folder / name).write_text('{}')
    (folder / "validation.json").write_text(json.dumps({"status": "passed"}))
    judge.save_judgment(folder, {"model": "test/judge", "judgment": judgment_data()})
    assert judge.judgment_status(folder)[1] == "Accepted"
    (folder / "tools.yaml").write_text('{}')
    assert judge.judgment_status(folder)[0] == "Stale"


def test_judge_corrects_its_own_evidence_without_regenerating_the_case(draft, monkeypatch, tmp_path, provider):
    judge_calls, pending = provider
    invalid = judgment_data("flag")
    invalid["findings"][0]["evidence"] = "A paraphrase not present in the case"
    pending[:] = [invalid, judgment_data("pass")]
    author_calls = configure_generation(draft, monkeypatch, tmp_path)
    generate.main()
    assert len(author_calls) == 1 and len(judge_calls) == 2
    assert "Correct only your structured review" in judge_calls[1]["input"][-1]["content"]
    record = json.loads((tmp_path / "dispatch/small/judgment.json").read_text())
    assert record["status"] == "completed" and "error" not in record
    assert record["attempts"][0]["error"] and record["attempts"][1]["error"] is None
    assert record["judgment"]["verdict"] == "pass"


def test_bad_evidence_is_preserved_as_an_unverified_human_readable_review(draft, monkeypatch, tmp_path, provider):
    _, pending = provider
    invalid = judgment_data("flag")
    invalid["findings"][0].update(location="/case/tools/route_0/response", evidence="Not the actual tool response")
    pending[:] = [invalid]
    calls = configure_generation(draft, monkeypatch, tmp_path)
    with pytest.raises(SystemExit) as result:
        generate.main()
    assert result.value.code == 2 and len(calls) == 1
    folder = tmp_path / "dispatch/small"
    text = (folder / "judgment.md").read_text()
    assert "unverified" in text and "route_0/response" in text and "Human decision" in text
    assert "| Acceptance | Needs review |" in (folder / "README.md").read_text()
    record = json.loads((folder / "judgment.json").read_text())
    assert record["judgment"] is None and len(record["attempts"]) == 2


def test_valid_draft_is_on_disk_before_the_first_judge_call(draft, monkeypatch, tmp_path, provider):
    _, pending = provider
    pending[:] = [("invalid JSON", "completed")]
    configure_generation(draft, monkeypatch, tmp_path)
    original_judge = generate.judge_case

    def inspect_checkpoint(*arguments):
        checkpoints = list((tmp_path / "pipeline/runs").glob("*/valid_01"))
        assert len(checkpoints) == 1
        assert (checkpoints[0] / "spec.yaml").exists()
        assert json.loads((checkpoints[0] / "validation.json").read_text())["status"] == "passed"
        assert list(checkpoints[0].parent.glob("attempt_01.json"))
        return original_judge(*arguments)

    monkeypatch.setattr(generate, "judge_case", inspect_checkpoint)
    with pytest.raises(SystemExit) as result:
        generate.main()
    assert result.value.code == 2


def test_exhausted_semantic_repairs_keep_every_attempt_and_valid_draft(draft, monkeypatch, tmp_path, provider):
    _, pending = provider
    pending[:] = [judgment_data("repair")]
    configure_generation(draft, monkeypatch, tmp_path)
    with pytest.raises(SystemExit) as result:
        generate.main()
    assert result.value.code == 1
    run = next((tmp_path / "pipeline/runs").iterdir())
    assert len(list(run.glob("attempt_*.json"))) == 15
    assert len(list(run.glob("valid_*/spec.yaml"))) == 15
    assert json.loads((run / "attempt_15.json").read_text())["judge"]["judgment"]["verdict"] == "repair"
    assert json.loads((run / "valid_15/validation.json").read_text())["status"] == "passed"
    assert not (tmp_path / "dispatch").exists()


def test_last_valid_draft_survives_later_static_failures(draft, monkeypatch, tmp_path, provider):
    _, pending = provider
    pending[:] = [judgment_data("repair")]
    configure_generation(draft, monkeypatch, tmp_path)
    calls = []

    def author(**arguments):
        data = draft.model_dump(by_alias=True, mode="json")
        if calls:
            data["spec"]["process"]["max_steps"] = 0
        calls.append(deepcopy(arguments))
        content = json.dumps(data)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content), finish_reason="stop")],
                               model_dump=lambda **options: {"content": content})

    monkeypatch.setattr(generate, "completion", author)
    with pytest.raises(SystemExit) as result:
        generate.main()
    assert result.value.code == 1
    run = next((tmp_path / "pipeline/runs").iterdir())
    assert len(list(run.glob("valid_*"))) == 1
    assert json.loads((run / "valid_01/validation.json").read_text())["status"] == "passed"
    assert json.loads((run / "attempt_15.json").read_text())["error"]


def test_standalone_judge_failure_preserves_a_readable_review(draft, monkeypatch, tmp_path, provider):
    _, pending = provider
    configure_generation(draft, monkeypatch, tmp_path)
    generate.main()
    folder = tmp_path / "dispatch/small"
    before = (folder / "spec.yaml").read_bytes()
    pending[:] = [("invalid JSON", "completed")]
    monkeypatch.setattr(sys, "argv", ["review.py", str(folder)])
    with pytest.raises(SystemExit) as result:
        review.main()
    assert result.value.code == 2
    assert (folder / "spec.yaml").read_bytes() == before
    assert judge.judgment_status(folder)[:2] == ("Error", "Needs review")
    assert (folder / "judgment.md").exists()
