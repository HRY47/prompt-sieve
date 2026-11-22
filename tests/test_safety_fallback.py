"""Issue #7: keep originals recoverable, never alter commands or errors, and
fall back safely when optimization fails."""
import io
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from promptsieve import optimize
from promptsieve.counters import HeuristicCounter
from promptsieve.errors import UsageError
from promptsieve.integrations import run as run_module
from promptsieve.strategies.logs import LogCompressor
from promptsieve.strategies.normalize import normalize

ROOT = Path(__file__).parent.parent
TS = "2026-11-20T10:00:00.1234567Z "


def _ci_traceback_log():
    """A GitHub Actions style log: every line carries a timestamp prefix."""
    lines = [TS + f"collecting step {i}" for i in range(400)]
    lines[200] = TS + "Traceback (most recent call last):"
    for k in range(8):
        lines[201 + 2 * k] = TS + f'  File "/app/mod{k}.py", line {k + 10}, in f{k}'
        lines[202 + 2 * k] = TS + f"    return f{k + 1}(x)"
    lines[217] = TS + "KeyError: 'customer_id'"
    return "\n".join(lines)


def _boom(*args, **kwargs):
    raise IndexError("PRIVATE_PROMPT_TEXT")


# -- errors and commands are kept, verbatim ----------------------------------------

def test_prefixed_traceback_keeps_every_frame_and_the_exception():
    log = _ci_traceback_log()
    out = LogCompressor().apply(log)
    assert TS + "KeyError: 'customer_id'" in out
    assert all(TS + f'  File "/app/mod{k}.py", line {k + 10}, in f{k}' in out for k in range(8))
    assert LogCompressor.verify(log, out) == [] and LogCompressor.altered(log, out) == []


def test_exception_class_names_are_required_diagnostics():
    original = "INFO start\nModuleNotFoundError: No module named 'x'\nKeyboardInterrupt\nINFO end"
    assert LogCompressor.verify(original, "INFO start\nINFO end") == [
        "ModuleNotFoundError: No module named 'x'", "KeyboardInterrupt"]


def test_test_ids_that_mention_errors_are_still_noise():
    passing = ["tests/test_api.py::test_raises_value_error PASSED", "tests/x.py::TestKeyError::test_a PASSED"] * 30
    log = "\n".join(["$ pytest -v", *passing, "ERROR: one thing failed", "1 failed, 60 passed in 0.5s"])
    out = LogCompressor().apply(log)
    assert "PASSED" not in out and "ERROR: one thing failed" in out


def test_timestamped_repeated_commands_collapse_and_still_verify():
    log = "\n".join([TS + "INFO start", *[f"2026-11-20T10:00:0{i}Z + make check" for i in range(5)],
                     TS + "ERROR: check failed"])
    out = LogCompressor().apply(log)
    assert "... [previous line repeated 4 more times]" in out
    assert LogCompressor.verify(log, out) == [] and LogCompressor.altered(log, out) == []


def test_repeat_note_is_never_shown_without_its_line():
    lines = [f"info: step {i}" for i in range(1000)]
    lines[490:497] = ["retrying the upload to the artifact store now"] * 7
    lines[497:500] = ["info: a", "info: b", "ERROR: upload failed"]  # note sits at the context edge
    out = LogCompressor(max_lines=100, context=3).apply("\n".join(lines))
    assert ("retrying the upload to the artifact store now\n"
            "... [previous line repeated 6 more times]\ninfo: a\ninfo: b\nERROR: upload failed") in out


def test_repeated_command_is_collapsed_without_editing_it():
    cmd = "+ curl -fsS https://example.com/health"
    log = "\n".join(["INFO starting", *[cmd] * 5, "ERROR: health check failed", "INFO done"])
    out = LogCompressor().apply(log)
    assert f"{cmd}\n... [previous line repeated 4 more times]\n" in out
    assert "[x" not in out and LogCompressor.altered(log, out) == []


def test_repeat_note_is_never_longer_than_the_lines_it_replaces():
    log = "\n".join(["INFO a", "ok", "ok", "ERROR: x failed"])
    out = LogCompressor().apply(log)
    assert "ok\nok\n" in out and "repeated" not in out


def test_echoed_commands_survive_focus_on_long_logs():
    lines = [f"info: step {i} done" for i in range(1000)]
    lines[100] = "$ pytest -q tests/test_payments.py"
    lines[101] = TS + "+ make -C build check"
    lines[900] = "ERROR: database connection refused"
    log = "\n".join(lines)
    out = LogCompressor(max_lines=100).apply(log)
    assert "$ pytest -q tests/test_payments.py" in out and TS + "+ make -C build check" in out
    assert "info: step 300 done" not in out
    assert LogCompressor.verify(log, out) == []
    assert LogCompressor.verify(log, out.replace("$ pytest -q tests/test_payments.py\n", "")) == [
        "$ pytest -q tests/test_payments.py"]


def test_altered_flags_any_edited_line_but_accepts_notes_and_stripped_timestamps():
    original = "\n".join([TS + "INFO a", "ERROR: x failed", "b", "b", "b"])
    assert LogCompressor.altered(original, "INFO a\nERROR: x failed\n... [3 lines omitted]\n") == []
    assert LogCompressor.altered(original, "ERROR: x failed  [x2]\nb") == ["ERROR: x failed  [x2]"]
    assert LogCompressor.altered(original, "b\nERROR: x failed") == ["ERROR: x failed"]  # order matters
    out = LogCompressor(strip_timestamps=True).apply(original)
    assert LogCompressor.altered(original, out) == []


def test_optimizer_rejects_log_output_that_edits_a_line(monkeypatch):
    log = (ROOT / "examples" / "pytest_run.log").read_text(encoding="utf-8")
    real = LogCompressor.apply
    monkeypatch.setattr(LogCompressor, "apply",
                        lambda self, text: real(self, text).replace("qty=2)", "qty=3)"))  # not a diagnostic
    result = optimize(log, counter=HeuristicCounter(), strategies=["logs"], cache=False)
    logs = next(c for c in result.candidates if c.name == "logs")
    assert not logs.passed and "altered 1 retained line(s)" in logs.reasons
    assert result.best.name != "logs"


def test_normalize_keeps_whitespace_after_a_backslash():
    assert normalize("docker run \\   \n  --rm img\n") == "docker run \\   \n  --rm img\n"
    assert normalize("echo a \\\t\t\n") == "echo a \\\t\t\n"
    assert normalize("plain text   \nnext\t\n") == "plain text\nnext\n"  # unchanged elsewhere


# -- failures fall back to the original ---------------------------------------------

def test_crashing_strategy_is_skipped_and_reported_without_details(monkeypatch):
    log = (ROOT / "examples" / "pytest_run.log").read_text(encoding="utf-8")
    monkeypatch.setattr(LogCompressor, "apply", _boom)
    result = optimize(log, counter=HeuristicCounter(), strategies=["logs"], cache=False)
    assert result.best.name in ("original", "normalize") and result.original_text == log
    assert "logs: compression failed (IndexError); candidate skipped" in result.warnings
    assert "PRIVATE_PROMPT_TEXT" not in result.to_json()


@pytest.mark.parametrize("error", [KeyError, ValueError, IndexError, AttributeError, MemoryError])
def test_any_unexpected_error_returns_the_original(error):
    class BrokenCounter:  # fails outside any single strategy
        name = "broken"

        def count(self, text):
            raise error("PRIVATE_PROMPT_TEXT")

    result = optimize("keep this exact text", counter=BrokenCounter(), cache=False)
    assert result.best.name == "original" and result.best.text == "keep this exact text"
    assert result.warnings == [f"optimization failed ({error.__name__}); original returned"]
    assert "PRIVATE_PROMPT_TEXT" not in result.to_json()


def test_configuration_errors_are_still_raised_not_hidden():
    counter = HeuristicCounter()
    with pytest.raises(UsageError):
        optimize("x", counter=counter, log_options={"context": -1})
    with pytest.raises(UsageError):
        optimize("x", counter=counter, log_options={"no_such_option": 1})
    with pytest.raises(UsageError, match="max_tokens"):
        optimize("long prose " * 100, counter=counter, max_tokens=1)


def test_unavailable_translator_keeps_the_other_candidates(monkeypatch):
    import promptsieve.strategies.translate as translate
    monkeypatch.setattr(translate, "get_translator", lambda backend: _boom())
    log = (ROOT / "examples" / "pytest_run.log").read_text(encoding="utf-8")
    result = optimize(log, counter=HeuristicCounter(), strategies=["logs"], langs=["fa"],
                      mode="full", cache=False)
    assert result.best.name == "logs"
    assert next(c for c in result.candidates if c.name == "translate:fa").reasons == [
        "translator unavailable (IndexError)"]


def test_run_prints_original_output_and_status_when_compression_fails(monkeypatch, tmp_path):
    monkeypatch.setattr(run_module, "shrink", _boom)
    seen, out = [], io.BytesIO()
    code = run_module.run_command(
        [sys.executable, "-c", "import sys; sys.stdout.write('important output\\n'); sys.exit(3)"],
        out=out, env={**os.environ, "PROMPTSIEVE_LOG_DIR": str(tmp_path)}, observer=seen.append)
    assert code == 3 and out.getvalue().replace(b"\r\n", b"\n") == b"important output\n"
    assert seen[0]["disposition"] == "compression_fallback" and seen[0]["visible"] == seen[0]["original"]


# -- CLI ----------------------------------------------------------------------------

def _cli(*args, stdin=None, env=None):
    return subprocess.run([sys.executable, "-m", "promptsieve", *args], input=stdin, capture_output=True,
                          text=True, cwd=ROOT, env={**os.environ, **(env or {})})


def test_cli_writes_nothing_when_the_fallback_is_not_verified(tmp_path):
    # A deadline too short to count anything gives an unverified fallback.
    dest = tmp_path / "out.log"
    p = _cli("compress", "examples/pytest_run.log", "-c", "heuristic", "--timeout", "0.001",
             "--max-tokens", "100000", "-o", str(dest), "-q")
    assert p.returncode == 2 and "nothing was written" in p.stderr
    assert not dest.exists()
    p = _cli("compress", "examples/pytest_run.log", "-c", "heuristic", "--timeout", "0.001",
             "--max-tokens", "100000", "-q")
    assert p.returncode == 2 and p.stdout == ""


def test_cli_stdin_writes_original_when_it_cannot_be_saved(tmp_path):
    log = (ROOT / "examples" / "pytest_run.log").read_text(encoding="utf-8")
    blocker = tmp_path / "not-a-directory"
    blocker.write_text("")
    p = _cli("compress", "-", "-c", "heuristic", "-q", stdin=log, env={"PROMPTSIEVE_LOG_DIR": str(blocker)})
    assert p.returncode == 0 and p.stdout == log
    assert "could not save the full input; writing it unshortened" in p.stderr


def test_cli_stdin_no_save_and_json_report(tmp_path):
    log = (ROOT / "examples" / "pytest_run.log").read_text(encoding="utf-8")
    env = {"PROMPTSIEVE_LOG_DIR": str(tmp_path)}
    p = _cli("compress", "-", "-c", "heuristic", "--no-save", "-q", stdin=log, env=env)
    assert p.returncode == 0 and "PASSED" not in p.stdout and not list(tmp_path.iterdir())
    p = _cli("compress", "-", "-c", "heuristic", "--json", stdin=log, env=env)
    saved = Path(json.loads(p.stderr)["original_saved_to"])
    assert p.returncode == 0 and saved.read_text(encoding="utf-8") == log


def test_cli_file_input_is_not_copied_and_original_bytes_are_written_exactly(tmp_path):
    src, dest = tmp_path / "prompt.txt", tmp_path / "out.txt"
    src.write_bytes(b"This is a longer line of ordinary prose for the reader.\r\n" * 3)
    env = {"PROMPTSIEVE_LOG_DIR": str(tmp_path / "logs")}
    p = _cli("compress", str(src), "-c", "heuristic", "-o", str(dest), "-q", env=env)
    assert p.returncode == 0, p.stderr
    assert dest.read_bytes() == src.read_bytes()  # no CRLF -> CRCRLF on Windows
    assert not (tmp_path / "logs").exists()
