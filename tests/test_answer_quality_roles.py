"""Exposed fixtures never become independent holdouts by default."""
import json
from pathlib import Path

import pytest

from promptsieve.benchmark import answer_quality as aq

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("version", ["answer-quality-v1", "answer-quality-holdout-v2"])
def test_exposed_sets_default_to_challenge_role(version):
    cases = aq.load_suite(ROOT / "benchmarks" / version / "cases.jsonl")
    result = aq.prepare(cases[:1])
    assert result["evaluation_role"] == "regression_challenge"
    assert result["schema_version"] == 3


def test_explicit_invalid_holdout_role_is_rejected():
    cases = aq.load_suite(ROOT / "benchmarks/answer-quality-v1/cases.jsonl")
    with pytest.raises(ValueError, match="evaluation role"):
        aq.prepare(cases[:1], evaluation_role="prospective_holdout")


def test_cli_records_explicit_regression_role(tmp_path, capsys):
    source = ROOT / "benchmarks/answer-quality-v1/cases.jsonl"
    aq.main(["offline", "--cases", str(source), "--evaluation-role", "post_fix_regression",
             "--output", str(tmp_path / "run")])
    result = json.loads((tmp_path / "run/results.json").read_text())
    assert result["evaluation_role"] == "post_fix_regression"


def test_empty_missing_timeout_runtime_invalid_and_grader_failures_are_distinct(monkeypatch):
    cases = aq.load_suite(ROOT / "benchmarks/answer-quality-v1/cases.jsonl")[:3]
    prepared = aq.prepare(cases)
    slots = [(row, arm) for row in prepared["cases"] for arm in aq.ARMS]
    values = ["", None, "timeout", "runtime", "not JSON", "trigger grading failure"]
    responses = []
    for index, ((row, arm), value) in enumerate(zip(slots, values)):
        if index == 1:
            continue
        response = {"id": row["id"], "arm": arm, "prompt_sha256": row["arms"][arm]["prompt_sha256"]}
        response["error" if index in (2, 3) else "answer"] = value
        if index in (2, 3):
            response["error_type"] = "timeout" if index == 2 else "provider_runtime"
        responses.append(response)
    real = aq.grade_answer
    def grade(answer, expected, method):
        if answer == "trigger grading failure":
            raise RuntimeError("PRIVATE_DETAILS")
        return real(answer, expected, method)
    monkeypatch.setattr(aq, "grade_answer", grade)
    envelope = {"prepared_sha256": prepared["artifact_sha256"], "measurement_kind": "model_generated_answers",
                "model": "unit-test-double", "settings": {"temperature": 0},
                "source": "fabricated unit-test observations only", "responses": responses}
    result = aq.evaluate_answers(prepared, envelope)
    observations = [row["arms"][arm] for row in result["cases"] for arm in aq.ARMS]
    assert [o["correct"] for o in observations] == [False, None, None, None, False, None]
    assert [o["answer_status"] for o in observations] == [
        "answered_empty", "unavailable", "provider_failure", "provider_failure", "answered", "evaluation_failure"]
    assert result["summary"]["baseline"]["graded_answers"] == 2
    assert result["summary"]["baseline"]["observed_accuracy"] == 0
    assert observations[2]["failure_type"] == "timeout"
    assert observations[3]["failure_type"] == "provider_runtime"
    assert result["summary"]["baseline"]["provider_failure_types"]["timeout"] == 1
    assert result["summary"]["optimized"]["provider_failure_types"]["provider_runtime"] == 1
    assert "PRIVATE_DETAILS" not in json.dumps(result)
