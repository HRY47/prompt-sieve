"""Production regressions from independent review; no answer evaluator dependency."""
import json
from pathlib import Path

import pytest

from promptsieve import optimize
from promptsieve.counters import HeuristicCounter
from promptsieve.strategies.logs import LogCompressor

REPRODUCTIONS = [json.loads(line) for line in
                (Path(__file__).parent / "fixtures/log-context-review.jsonl").read_text(encoding="utf-8").splitlines()]


def log(binding, error, distractor="INFO routine step complete"):
    lines = [f"2026-11-23T18:00:00Z INFO batch {i} inspected" for i in range(500)]
    lines[50], lines[51], lines[400] = binding, distractor, error
    return "\n".join(lines) + "\n"


@pytest.mark.parametrize("case", REPRODUCTIONS, ids=lambda c: c["id"])
def test_reported_real_diagnostic_regressions(case):
    source = case["prompt"]
    result = optimize(source, counter=HeuristicCounter(), cache=False)
    assert result.best.name == "logs"
    assert result.best.tokens < result.original_tokens / 2
    assert LogCompressor.verify(source, result.best.text) == []
    if case["id"] == "rust-previous-error":
        assert 'error[E0308]: mismatched types' in result.best.text
        assert 'due to 1 previous error' in result.best.text
    elif case["id"] == "python-chained-exception":
        assert "KeyError: 'tenant_code'" in result.best.text
        assert "RuntimeError: dispatch aborted" in result.best.text
        assert "During handling of the above exception" in result.best.text
    elif case["id"] == "question-above":
        assert "What caused the error above?" in result.best.text.splitlines()


@pytest.mark.parametrize("binding,error", [
    ("INFO req_8f3a2c belongs to tenant plum", "ERROR: req_8f3a2c terminated"),
    ("INFO trace=8ab3c4d5e6f708192a3b4c5d6e7f8091 route=plum", "ERROR: 8ab3c4d5e6f708192a3b4c5d6e7f8091 terminated"),
    ("INFO payment pi_4StRxA67kLm9 belongs to tenant plum", "ERROR: pi_4StRxA67kLm9 terminated"),
    ("INFO job_id=482 owner=plum", "ERROR: job 482 terminated"),
    ('INFO {"job_id": "482", "owner": "plum"}', "ERROR: job_id=482 terminated"),
])
def test_common_identifier_forms_retain_context_without_nearby_noise(binding, error):
    source = log(binding, error, "INFO nearby but unrelated secret_value")
    output = LogCompressor().apply(source)
    assert binding in output.splitlines()
    assert "secret_value" not in output
    assert LogCompressor.verify(source, output) == []
    assert binding in LogCompressor.verify(source, output.replace(binding + "\n", ""))


@pytest.mark.parametrize("binding,error", [
    ("INFO count=482 owner=plum", "ERROR: job 482 terminated"),
    ("INFO request_id=482 owner=plum", "ERROR: job 482 terminated"),
    ("INFO job_id=4820 owner=plum", "ERROR: job 482 terminated"),
    ("INFO retry_count=482 owner=plum", "ERROR: retries exhausted at 482"),
    ("INFO service_name belongs to plum", "ERROR: service_name terminated"),
])
def test_ordinary_words_numbers_and_other_namespaces_do_not_link(binding, error):
    output = LogCompressor(context=0).apply(log(binding, error))
    assert binding not in output
    assert error in output


def test_preamble_and_question_do_not_seed_context_or_verification():
    binding = "INFO op-903 belongs to team cyan"
    source = "Please inspect op-903.\n\n" + log(binding, "ERROR: service unavailable")
    source += "\nWhich error affected operation op-903?\n"
    output = LogCompressor().apply(source)
    assert binding not in output
    assert output.startswith("Please inspect op-903.\n\n")
    assert "Which error affected operation op-903?" in output.splitlines()
    assert LogCompressor.verify(source, output) == []


def test_compound_prefixes_do_not_link_all_lines_through_a_timestamp():
    source = log("INFO req_f81b2a belongs to tenant plum", "ERROR: req_f81b2a terminated")
    source = "\n".join("worker-2 | " + line for line in source.splitlines()) + "\n"
    output = LogCompressor().apply(source)
    assert "tenant plum" in output
    assert "batch 300 inspected" not in output
    assert LogCompressor.verify(source, output) == []


def test_high_fanout_preserves_evidence_instead_of_capping_it():
    lines = [f"INFO job_id=482 state={i}" for i in range(10000)]
    source = "\n".join([*lines, "ERROR: job 482 terminated"]) + "\n"
    output = LogCompressor(context=0).apply(source)
    delivered = set(output.splitlines())
    assert all(line in delivered for line in lines)
    assert LogCompressor.verify(source, output) == []


def test_ambiguous_history_is_not_claimed_to_be_resolved():
    binding = "INFO selected checkpoint is checkpoint_cobalt"
    error = "ERROR: recover the checkpoint configured previously"
    source = log(binding, error)
    output = LogCompressor().apply(source)
    # Explicitly document the unresolved information loss rather than asserting
    # a generic word such as 'previously' proves that all output must be kept.
    assert error in output and binding not in output
