"""Review-driven methodology checks; fabricated responses are unit-test data only."""
import copy
import hashlib
import json
from pathlib import Path

import pytest

from promptsieve.benchmark import answer_quality as aq
from promptsieve.benchmark.provenance import source_manifest, verify_sources

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def snapshot():
    cases = aq.load_suite(ROOT / "benchmarks/answer-quality-v1/cases.jsonl")
    return aq.prepare(cases[:3] + cases[5:6])


def responses(prepared):
    return {"measurement_kind": "model_generated_answers", "prepared_sha256": prepared["artifact_sha256"],
            "model": "unit-test-double", "settings": {"temperature": 0},
            "source": "fabricated unit-test responses, not model evidence",
            "responses": [{"id": row["id"], "arm": arm,
                           "prompt_sha256": row["arms"][arm]["prompt_sha256"], "answer": row["expected"]}
                          for row in prepared["cases"] for arm in aq.ARMS]}


def test_compressed_comparisons_and_unchanged_controls_have_separate_denominators(snapshot):
    groups = snapshot["summary"]["groups"]
    assert groups["compressed"]["scheduled_cases"] == 1
    assert groups["unchanged_control"]["scheduled_cases"] == 3
    for row in snapshot["cases"]:
        identical = row["arms"]["baseline"]["prompt"] == row["arms"]["optimized"]["prompt"]
        assert (row["comparison_group"] == "unchanged_control") == identical
    value = responses(snapshot)
    value["responses"][-1]["answer"] = "wrong"
    report = aq.evaluate_answers(snapshot, value)
    assert report["summary"]["groups"]["compressed"]["optimized"]["accuracy"] == 0
    assert report["summary"]["groups"]["unchanged_control"]["optimized"]["accuracy"] == 1


def test_provider_failure_and_missing_response_are_unknown_not_wrong(snapshot):
    value = responses(snapshot)
    value["responses"][0].pop("answer")
    value["responses"][0]["error"] = "provider timeout"
    value["responses"][1]["answer"] = "wrong"
    value["responses"].pop()
    report = aq.evaluate_answers(snapshot, value)
    baseline, optimized = (report["summary"][arm] for arm in aq.ARMS)
    assert baseline["incorrect"] == 0 and baseline["unmeasured"] == 1
    assert baseline["reliability"]["provider_failure"] == 1
    assert baseline["observed_accuracy"] == 1 and baseline["graded_answers"] == 3
    assert optimized["incorrect"] == 1 and optimized["graded_answers"] == 3
    assert optimized["observed_accuracy"] == 2 / 3
    assert len(report["summary"]["incomplete_pairs"]) == 2
    assert report["summary"]["regressions"] == []


def test_grading_exception_is_preserved_as_evaluation_failure(snapshot, monkeypatch):
    def crash(*args):
        raise RuntimeError("PRIVATE_SENTINEL")
    monkeypatch.setattr(aq, "grade_answer", crash)
    report = aq.evaluate_answers(snapshot, responses(snapshot))
    assert report["summary"]["baseline"]["incorrect"] == 0
    assert report["summary"]["baseline"]["reliability"]["evaluation_failure"] == 4
    assert report["summary"]["baseline"]["observed_accuracy"] is None
    assert "PRIVATE_SENTINEL" not in json.dumps(report)


def test_multiple_trials_retain_independent_failures_and_provenance(snapshot, tmp_path):
    first, second = responses(snapshot), responses(snapshot)
    first.update(trial_id="repeat-1", source="unit-test artifact 1")
    second.update(trial_id="repeat-2", source="unit-test artifact 2")
    second["responses"] = []
    envelope = {"prepared_sha256": snapshot["artifact_sha256"], "measurement_kind": "model_generated_answers",
                "trials": [first, second]}
    report = aq.evaluate_answers(snapshot, envelope)
    assert report["summary"]["scheduled_trials"] == 2
    assert report["summary"]["comparable_settings"]
    assert report["summary"]["trial_summaries"]["repeat-1"]["baseline"]["accuracy"] == 1
    assert report["summary"]["trial_summaries"]["repeat-2"]["baseline"]["accuracy"] is None
    assert report["summary"]["pooled"]["scheduled_cases"] == 8
    assert report["trials"][0]["generation_source"] != report["trials"][1]["generation_source"]
    assert report["trials"][0]["cases"][0]["arms"]["baseline"]["correct"]
    assert report["trials"][1]["cases"][0]["arms"]["baseline"]["correct"] is None
    aq.write_report(report, tmp_path / "trial-batch")
    with pytest.raises(FileExistsError):
        aq.write_report(report, tmp_path / "trial-batch")
    envelope["trials"].append(copy.deepcopy(first))
    with pytest.raises(ValueError, match="duplicate"):
        aq.evaluate_answers(snapshot, envelope)


def test_source_manifest_handles_line_endings_additions_and_source_changes(tmp_path):
    package = tmp_path / "src/example"
    package.mkdir(parents=True)
    source = package / "sample.py"
    source.write_bytes(b"number = 8\r\n")
    manifest = source_manifest(package)
    assert verify_sources(manifest, tmp_path)["passed"]
    source.write_bytes(b"number = 8\n")
    checked = verify_sources(manifest, tmp_path)
    assert checked["passed"] and checked["line_endings_only"] == ["src/example/sample.py"]
    source.write_bytes(b"number = 9\n")
    assert not verify_sources(manifest, tmp_path)["passed"]
    source.write_bytes(b"number = 8\n")
    (package / "added.py").write_text("number = 10\n")
    assert verify_sources(manifest, tmp_path)["source_mismatches"] == ["src/example/added.py"]


def test_recorded_source_manifest_contains_exact_hashes_and_git_state(snapshot):
    manifest = snapshot["implementation"]
    assert manifest["git"]["head"]
    assert isinstance(manifest["git"]["dirty"], bool)
    assert manifest["git"]["dirty"] == bool(manifest["git"]["status_porcelain"])
    assert snapshot["implementation_sha256"] == manifest["normalized_sha256"]
    assert verify_sources(manifest, ROOT)["passed"]


def test_historical_observations_and_references_are_byte_identical():
    hashes = json.loads((ROOT / "benchmarks/answer-quality-review-v2/historical-files.json").read_text())
    for name, expected in hashes.items():
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == expected, name


def test_legacy_challenge_inputs_are_frozen_without_reexecuting_them():
    directory = ROOT / "benchmarks/answer-quality-holdout-v2"
    frozen = json.loads((directory / "freeze.json").read_text())
    for name, expected in frozen["files_sha256"].items():
        assert hashlib.sha256((directory / name).read_bytes()).hexdigest() == expected
    integrity = json.loads((directory / "integrity.json").read_text())
    for name, expected in integrity["files_sha256"].items():
        assert hashlib.sha256((directory / name).read_bytes()).hexdigest() == expected


def test_new_artifacts_have_frozen_integrity_and_honest_measurement_labels():
    directory = ROOT / "benchmarks/answer-quality-review-v2"
    for manifest in ("artifacts.json", "supplemental-artifacts.json"):
        frozen = json.loads((directory / manifest).read_text())
        for name, expected in frozen["files_sha256"].items():
            assert hashlib.sha256((directory / name).read_bytes()).hexdigest() == expected, name
    for name, role in (("v1-regression", "post_fix_regression"),
                       ("holdout-first-observation", "prospective_holdout")):
        # Raw archived terminology is not a claim of independence. The v3
        # classification-corrections sidecar supersedes that historical label.
        report = aq.strict_json((directory / name / "results.json").read_text(encoding="utf-8"))
        unsigned = {k: v for k, v in report.items() if k != "artifact_sha256"}
        assert report["artifact_sha256"] == aq.digest(unsigned)
        assert report["summary"] == aq.summarize(report)
        assert report["evaluation_role"] == role
        assert report["summary"]["optimized"]["accuracy"] is None
        assert report["summary"]["optimized"]["evidence_failures"]
    lock = json.loads((ROOT / "benchmarks/answer-quality-holdout-v2/evaluation-lock.json").read_text())
    # Archived observations bind to their recorded source snapshot, not whatever
    # production revision a later checkout (or benchmark-only commit) uses.
    hashes = {name: value["lf_sha256"] for name, value in lock["implementation"]["files"].items()}
    assert aq.digest(hashes) == lock["implementation"]["normalized_sha256"]
    for name in ("v1-regression", "holdout-first-observation"):
        report = json.loads((directory / name / "results.json").read_text())
        assert report["implementation_sha256"] == lock["implementation"]["normalized_sha256"]
