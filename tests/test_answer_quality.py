"""Deterministic evaluator tests; fabricated unit-test answers are never model evidence."""
import copy
import json
from pathlib import Path

import pytest

from promptsieve.benchmark import answer_quality as aq
from promptsieve.counters import HeuristicCounter

CASES = Path(__file__).resolve().parents[1] / "benchmarks/answer-quality-v1/cases.jsonl"


@pytest.fixture
def cases():
    return aq.load_suite(CASES)


@pytest.fixture(scope="module")
def prepared_snapshot():
    return aq.prepare(aq.load_suite(CASES))


@pytest.fixture
def prepared(prepared_snapshot):
    return copy.deepcopy(prepared_snapshot)


def answer_file(prepared):
    # Synthetic answers exercise grading only, not model capability.
    return {"prepared_sha256": prepared["artifact_sha256"],
            "measurement_kind": "model_generated_answers", "model": "unit-test-double",
            "source": "fabricated unit-test records; not actual generations",
            "settings": {"temperature": 0, "max_output_tokens": 256},
            "responses": [{"id": row["id"], "arm": arm,
                           "prompt_sha256": row["arms"][arm]["prompt_sha256"],
                           "answer": row["expected"]}
                          for row in prepared["cases"] for arm in aq.ARMS]}


def test_offline_is_reproducible_and_does_not_claim_accuracy(cases, prepared):
    assert aq.prepare(cases) == prepared
    assert len(prepared["cases"]) == 12
    assert prepared["measurement_kind"] == "offline_information_preservation"
    assert prepared["model"] is None and prepared["provider_usage"] is None
    assert prepared["token_measurement"] == "heuristic estimate"
    for arm in aq.ARMS:
        assert prepared["summary"][arm]["accuracy"] is None
        assert prepared["summary"][arm]["unmeasured"] == 12
    assert prepared["summary"]["baseline"]["evidence_failures"] == []
    assert prepared["summary"]["compression_status"]["compressed"] > 0
    assert prepared["summary"]["compression_status"]["skipped"] > 0


def test_frozen_observation_integrity_and_fixture_version(cases):
    report = aq.strict_json((CASES.parent / "offline-results.json").read_text(encoding="utf-8"))
    assert report["suite_sha256"] == aq.digest(cases)
    assert report["artifact_sha256"] == aq.digest({k: v for k, v in report.items() if k != "artifact_sha256"})
    assert report["summary"] == aq.summarize(report)
    assert [r["id"] for r in report["cases"]] == [c["id"] for c in cases]
    assert report["measurement_kind"] == "offline_information_preservation"
    assert report["summary"]["baseline"]["accuracy"] is None


def damage_context(monkeypatch, cases):
    # Inject a faulty delivered candidate; do not require production to keep a bug.
    real = aq.optimize
    targets = [c["essential_lines"][0] for c in cases
               if c["id"] in ("aq1-buried-context", "aq1-request-binding")]
    def damaged(text, **kwargs):
        result = real(text, **kwargs)
        for line in targets:
            if line in text:
                result.best.text = text.replace(line + "\n", "")
        return result
    monkeypatch.setattr(aq, "optimize", damaged)


def test_exposed_context_losses_remain_negative_results(monkeypatch, cases):
    damage_context(monkeypatch, cases)
    prepared = aq.prepare(cases)
    failures = prepared["summary"]["optimized"]["evidence_failures"]
    assert "aq1-buried-context" in failures and "aq1-request-binding" in failures
    assert len(prepared["cases"]) == prepared["summary"]["scheduled_cases"]
    row = next(r for r in prepared["cases"] if r["id"] == "aq1-buried-context")
    assert row["arms"]["optimized"]["correct"] is None  # no inferred LLM failure
    assert row["arms"]["optimized"]["evidence"]["missing_lines"]


@pytest.mark.parametrize("original,damaged", [
    ("KeyError: 'currency_code'", "KeyError: 'currency'"),
    ('  File "/srv/receipts/parse.py", line 73, in parse_receipt',
     '  File "/srv/receipts/parser.py", line 73, in parse_receipt'),
    ('+ sync --dry-run --source "/srv/in box"', '+ sync --source /srv/in box'),
    ("request r-174 belongs to tenant violet", "request r-173 belongs to tenant violet"),
    ("Never overwrite the source", "Overwrite the source"),
])
def test_independent_evidence_rejects_changed_essential_lines(original, damaged):
    assert aq.check_evidence(original, [original])["passed"]
    result = aq.check_evidence(damaged, [original])
    assert not result["passed"] and result["missing_lines"] == [original]


def test_evidence_requires_multiplicity_and_order():
    assert not aq.check_evidence("ERROR: b\nERROR: a", ["ERROR: a", "ERROR: b"])["passed"]
    assert not aq.check_evidence("ERROR: a", ["ERROR: a", "ERROR: a"])["passed"]
    assert not aq.check_evidence("prefix ERROR: a suffix", ["ERROR: a"])["passed"]


@pytest.mark.parametrize("answer", [
    "user_id is wrong; use other_user_id", "USER_ID", "user_id or other_user_id", "", None,
])
def test_text_grader_rejects_ambiguous_substring_case_and_empty_answers(answer):
    assert not aq.grade_answer(answer, "user_id", "literal")
    assert aq.grade_answer("user_id\n", "user_id", "literal")


@pytest.mark.parametrize("answer", [
    '{"id":48,"enabled":false}', '{"id":"0048","enabled":0}',
    '{"id":"0048","enabled":false,"extra":true}',
    '{"id":"wrong","id":"0048","enabled":false}',
    '```json\n{"id":"0048","enabled":false}\n```',
    '{"id":"0048","enabled":NaN}',
])
def test_json_grader_rejects_wrong_types_extra_keys_duplicates_and_non_json(answer):
    assert not aq.grade_answer(answer, '{"id":"0048","enabled":false}', "json")


def test_json_grader_accepts_key_order_and_formatting_only():
    assert aq.grade_answer('{ "enabled": false, "id": "0048" }',
                           '{"id":"0048","enabled":false}', "json")


def test_paired_outcomes_and_missing_records_keep_full_denominator(prepared):
    answers = answer_file(prepared)
    answers["responses"][1]["answer"] = "wrong"  # regression
    answers["responses"][2]["answer"] = "wrong"  # improvement
    answers["responses"][4]["answer"] = "wrong"  # both wrong
    answers["responses"][5]["answer"] = "wrong"
    answers["responses"].pop()  # missing optimized slot
    report = aq.evaluate_answers(prepared, answers)
    summary = report["summary"]
    assert summary["regressions"] == [prepared["cases"][0]["id"]]
    assert summary["improvements"] == [prepared["cases"][1]["id"]]
    assert summary["both_wrong"] == [prepared["cases"][2]["id"]]
    assert len(summary["both_correct"]) == 8
    assert len(summary["incomplete_pairs"]) == 1
    assert summary["optimized"]["accuracy"] is None
    assert summary["optimized"]["observed_accuracy"] == 9 / 11
    assert summary["baseline"]["accuracy"] == 10 / 12
    assert summary["scheduled_cases"] == 12
    assert prepared["measurement_kind"] == "offline_information_preservation"  # independent snapshot


def test_missing_and_failed_answers_are_not_silently_excluded(prepared):
    answers = answer_file(prepared)
    answers["responses"] = answers["responses"][:2]
    answers["responses"][1].pop("answer")
    answers["responses"][1]["error"] = "request timed out"
    result = aq.evaluate_answers(prepared, answers)
    assert len(result["cases"]) == 12
    assert result["summary"]["optimized"]["incorrect"] == 0
    assert result["summary"]["optimized"]["unmeasured"] == 12
    assert result["summary"]["optimized"]["accuracy"] is None
    assert result["cases"][0]["arms"]["optimized"]["failure_reason"] == "request timed out"
    assert result["summary"]["regressions"] == []
    assert result["summary"]["optimized"]["reliability"]["provider_failure"] == 1


@pytest.mark.parametrize("answer", [None, {}])
def test_malformed_generations_are_failed_observations(prepared, answer):
    answers = answer_file(prepared)
    answers["responses"][0]["answer"] = answer
    result = aq.evaluate_answers(prepared, answers)
    assert result["cases"][0]["arms"]["baseline"]["answer_status"] == "unavailable"
    assert result["summary"]["baseline"]["incorrect"] == 0
    assert result["summary"]["baseline"]["unmeasured"] == 1


@pytest.mark.parametrize("answer", ["", " \n\t"])
def test_completed_empty_generations_are_incorrect_attempts(prepared, answer):
    answers = answer_file(prepared)
    answers["responses"][0]["answer"] = answer
    result = aq.evaluate_answers(prepared, answers)
    observation = result["cases"][0]["arms"]["baseline"]
    assert observation["correct"] is False and observation["answer"] == answer
    assert observation["answer_status"] == "answered_empty"
    assert result["summary"]["baseline"]["incorrect"] == 1
    assert result["summary"]["baseline"]["unmeasured"] == 0
    assert result["summary"]["baseline"]["reliability"]["answered_empty"] == 1


@pytest.mark.parametrize("mutation", ["duplicate", "unknown", "hash", "provenance", "settings", "both"])
def test_bad_imports_cannot_receive_valid_scores(prepared, mutation):
    answers = answer_file(prepared)
    if mutation == "duplicate":
        answers["responses"].append(copy.deepcopy(answers["responses"][0]))
    elif mutation == "unknown":
        answers["responses"][0]["id"] = "not-scheduled"
    elif mutation == "hash":
        answers["responses"][0]["prompt_sha256"] = "wrong"
    elif mutation == "provenance":
        answers["measurement_kind"] = "offline_reference_repair"
    elif mutation == "settings":
        answers["settings"] = {}
    else:
        answers["responses"][0]["error"] = "timeout"
    with pytest.raises(ValueError):
        aq.evaluate_answers(prepared, answers)


def test_tampered_preparation_is_rejected(prepared):
    answers = answer_file(prepared)
    prepared["cases"][0]["expected"] = "wrong"
    with pytest.raises(ValueError, match="integrity"):
        aq.evaluate_answers(prepared, answers)


@pytest.mark.parametrize("value", [None, [], "invalid"])
def test_invalid_answer_envelopes_are_rejected(prepared, value):
    with pytest.raises(ValueError):
        aq.evaluate_answers(prepared, value)


def test_invalid_response_identifiers_are_rejected(prepared):
    answers = answer_file(prepared)
    answers["responses"][0]["id"] = []
    with pytest.raises(ValueError):
        aq.evaluate_answers(prepared, answers)


def test_compression_exception_retains_original_and_next_cases(monkeypatch, cases):
    def fail(*args, **kwargs):
        raise RuntimeError("PRIVATE_SENTINEL")
    monkeypatch.setattr(aq, "optimize", fail)
    report = aq.prepare(cases)
    assert len(report["cases"]) == 12 and report["summary"]["optimization_failures"] == 12
    for row in report["cases"]:
        assert row["compression_status"] == "fallback"
        assert row["arms"]["baseline"]["prompt"] == row["arms"]["optimized"]["prompt"]
    assert "PRIVATE_SENTINEL" not in json.dumps(report)


def test_production_strategy_failure_is_visible(monkeypatch, cases):
    from promptsieve.strategies.logs import LogCompressor
    def fail(*args, **kwargs):
        raise IndexError("PRIVATE_SENTINEL")
    monkeypatch.setattr(LogCompressor, "apply", fail)
    report = aq.prepare(cases)
    assert report["summary"]["optimization_failures"] > 0
    row = next(r for r in report["cases"] if r["id"] == "aq1-python-error")
    assert row["compression_status"] == "fallback"
    assert row["arms"]["optimized"]["evidence"]["passed"]


def test_missing_counts_are_null_and_not_zero(cases):
    class BrokenCounter:
        name = "broken-test-counter"
        def count(self, text):
            raise RuntimeError("PRIVATE_SENTINEL")
    report = aq.prepare(cases, BrokenCounter())
    assert report["summary"]["baseline"]["tokens"] is None
    assert report["summary"]["compression_ratio"] is None
    assert report["summary"]["missing_measurements"] == 12
    assert "PRIVATE_SENTINEL" not in json.dumps(report)


def test_loader_rejects_invalid_and_self_inconsistent_references(tmp_path, cases):
    path = tmp_path / "cases.jsonl"
    for mutation in ("duplicate", "missing", "json", "version", "agreement"):
        case = copy.deepcopy(cases[0])
        case.pop("prompt_file", None)
        if mutation == "missing": case["essential_lines"] = ["absent reference"]
        if mutation == "json": case.update(grading="json", expected="not JSON")
        if mutation == "version": case["suite_version"] = "unknown"
        if mutation == "agreement": case["match"] = "same_as_original"
        path.write_text(json.dumps(case) + "\n" + (json.dumps(case) if mutation == "duplicate" else ""), encoding="utf-8")
        with pytest.raises(ValueError):
            aq.load_suite(path)


def test_reports_never_overwrite_and_requests_do_not_leak_references(tmp_path, prepared):
    output = tmp_path / "new"
    aq.write_report(prepared, output)
    assert json.loads((output / "results.json").read_text(encoding="utf-8")) == prepared
    requests = [json.loads(line) for line in (output / "requests.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(requests) == 24
    assert all(set(r) == {"id", "arm", "prompt", "prompt_sha256"} for r in requests)
    with pytest.raises(FileExistsError):
        aq.write_report(prepared, output)


def test_offline_cli_writes_negative_evidence_before_nonzero_exit(tmp_path, capsys, monkeypatch, cases):
    damage_context(monkeypatch, cases)
    output = tmp_path / "offline"
    assert aq.main(["offline", "--cases", str(CASES), "--output", str(output)]) == 1
    report = json.loads((output / "results.json").read_text(encoding="utf-8"))
    assert report["summary"]["optimized"]["evidence_failures"]
    assert report["summary"]["baseline"]["accuracy"] is None


def test_grade_cli_keeps_empty_import_and_fails_incomplete_run(tmp_path, prepared, capsys):
    aq.write_report(prepared, tmp_path / "offline")
    answers = answer_file(prepared)
    answers["responses"] = []
    path = tmp_path / "answers.json"
    path.write_text(json.dumps(answers), encoding="utf-8")
    assert aq.main(["grade", "--prepared", str(tmp_path / "offline/results.json"),
                    "--answers", str(path), "--output", str(tmp_path / "graded")]) == 1
    report = json.loads((tmp_path / "graded/results.json").read_text(encoding="utf-8"))
    assert len(report["summary"]["incomplete_pairs"]) == 12
