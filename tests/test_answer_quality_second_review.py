"""Schema-3 semantics and explicitly authorized metadata corrections."""
import hashlib
import json
from pathlib import Path

from promptsieve.benchmark import answer_quality as aq

ROOT = Path(__file__).resolve().parents[1]
REVIEW = ROOT / "benchmarks/answer-quality-review-v3"


def test_only_authorized_historical_metadata_was_changed():
    before = json.loads((REVIEW / "historical-files.json").read_text())
    amendments = json.loads((REVIEW / "metadata-amendments.json").read_text())["files"]
    assert set(amendments) == {"benchmarks/answer-quality-review-v2/validation.json",
                               "benchmarks/answer-quality-review-v2/supplemental-artifacts.json"}
    for name, expected in before.items():
        if name in amendments:
            assert amendments[name]["previous_sha256"] == expected
            expected = amendments[name]["current_sha256"]
        assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == expected, name


def test_public_commands_have_no_development_machine_paths():
    validation = (ROOT / "benchmarks/answer-quality-review-v2/validation.json").read_text()
    for private in ("/mnt/c/Users/", "/home/", "/tmp/promptsieve", "C:/Users/"):
        assert private not in validation
    assert "scripts/check_review_sets.py benchmark" in validation


def test_legacy_holdout_label_has_an_explicit_non_holdout_correction():
    correction = json.loads((REVIEW / "classification-corrections.json").read_text())
    assert correction["effective_role"] == "regression_challenge"
    assert "benchmarks/answer-quality-review-v2/holdout-first-observation/results.json" in correction["archived_paths"]
    assert "prospective_holdout" not in aq.EVALUATION_ROLES


def test_versioned_comparison_files_and_roles_have_integrity():
    for manifest in REVIEW.glob("*-integrity.json"):
        frozen = json.loads(manifest.read_text())
        for name, expected in frozen["files_sha256"].items():
            assert hashlib.sha256((REVIEW / name).read_bytes()).hexdigest() == expected, name
    snapshots = json.loads((REVIEW / "source-snapshots.json").read_text())
    for source in snapshots["sources"].values():
        raw = source["text"].encode("utf-8")
        assert hashlib.sha256(raw).hexdigest() == source["raw_sha256"]
        assert hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest() == source["lf_sha256"]
    profiles = [("v1-regression", "source-snapshots.json"),
                ("challenge-regression", "source-snapshots.json"),
                ("v1-final-regression", "final-source-snapshots-v2.json"),
                ("challenge-final-regression", "final-source-snapshots-v2.json")]
    for name, snapshot_file in profiles:
        snapshots = json.loads((REVIEW / snapshot_file).read_text())
        report = json.loads((REVIEW / name / "results.json").read_text())
        assert report["artifact_sha256"] == aq.digest({key: value for key, value in report.items() if key != "artifact_sha256"})
        assert report["summary"] == aq.summarize(report)
        assert report["evaluation_role"] in ("post_fix_regression", "regression_challenge")
        assert report["implementation"]["files"]["src/promptsieve/strategies/logs.py"]["lf_sha256"] == snapshots["sources"]["proposed"]["lf_sha256"]
        assert report["summary"]["optimized"]["accuracy"] is None


def test_repeated_measurements_used_identical_inputs_and_retained_evidence():
    for name in ("performance-comparison.json", "python-logger-performance.json", "final-paired-performance.json"):
        report = json.loads((REVIEW / name).read_text())
        assert report["repeats"] >= 3
        groups = {}
        for row in report["trials"]:
            groups.setdefault((row["style"], row["lines"]), []).append(row)
            assert row["seconds"] > 0 and row["peak_process_rss_bytes"] > 0
            if row["variant"] == "proposed":
                assert row["missing_essential_lines"] == []
                assert row["output_tokens"] < row["original_tokens"] / 10
        for rows in groups.values():
            assert len({row["input_sha256"] for row in rows}) == 1
            assert len(rows) == report["repeats"] * len({row["variant"] for row in rows})
