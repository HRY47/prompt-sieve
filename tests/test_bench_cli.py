import json
import os
import subprocess
import sys
from pathlib import Path

from promptsieve.bench import CommandRunner, load_cases, run_bench, score, summarize

ROOT = Path(__file__).parent.parent
PY = sys.executable


def test_score_modes():
    assert score("The failing test is test_checkout_total.", "test_checkout_total", "contains")
    assert score("26.25", "26.25", "exact")
    assert score("total=26.25", r"26\.2\d", "regex")
    assert score("Answer: B", None, "same_as_original", reference_answer="answer: b")
    assert not score("Answer: C", None, "same_as_original", reference_answer="Answer: B, because of the tax rule")


def test_bench_with_command_runner(tmp_path, counter):
    # a fake "model": answers with the first FAILED test name it sees in the prompt
    model = tmp_path / "model.py"
    model.write_text("import sys,re\nm=re.search(r'::(\\w+) FAILED', sys.stdin.read())\nprint(m.group(1) if m else 'none')\n")
    cases = tmp_path / "cases.jsonl"
    (tmp_path / "pytest_run.log").write_text((ROOT / "examples" / "pytest_run.log").read_text(encoding="utf-8"), encoding="utf-8")
    cases.write_text(json.dumps({"id": "log1", "prompt_file": "pytest_run.log",
                                 "question": "Which test failed?", "expected": "test_checkout_total"}) + "\n")
    results = run_bench(load_cases(str(cases)), CommandRunner(f"{PY} {model}"), {"counter": counter})
    s = summarize(results)
    assert s["original_accuracy"] == 1.0 and s["optimized_accuracy"] == 1.0
    assert s["token_savings"] > 0.9
    assert s["answers_changed_vs_original"] == 0


def run_cli(*args, stdin=None, env=None):
    return subprocess.run([PY, "-m", "promptsieve", *args], input=stdin, capture_output=True, text=True, cwd=ROOT,
                          env=None if env is None else {**os.environ, **env})


def test_cli_compress_stdin(tmp_path):
    log = (ROOT / "examples" / "pytest_run.log").read_text()
    p = run_cli("compress", "-", "-c", "heuristic", stdin=log, env={"PROMPTSIEVE_LOG_DIR": str(tmp_path)})
    assert p.returncode == 0, p.stderr
    assert "test_checkout_total FAILED" in p.stdout and "PASSED" not in p.stdout
    assert "-> logs" in p.stderr
    # POSIX saves a flat log; Windows saves output.log in a fresh private folder.
    saved = list(tmp_path.rglob("*.log"))  # piped input exists nowhere else
    assert len(saved) == 1 and saved[0].read_text(encoding="utf-8") == log
    assert f"saved to {saved[0]}" in p.stderr


def test_cli_count():
    p = run_cli("count", "examples/prompt.md", "-c", "heuristic")
    assert p.returncode == 0 and "heuristic" in p.stdout


def test_cli_experiment_json():
    p = run_cli("experiment", "examples/prompt.md", "-c", "heuristic", "--json")
    assert p.returncode == 0, p.stderr
    assert json.loads(p.stdout)["best"] in ("original", "normalize")
