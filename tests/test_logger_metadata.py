"""Logging envelopes are not entity bindings; message identities still are."""
import json
import sys
from pathlib import Path

import pytest

from promptsieve import optimize
from promptsieve.counters import HeuristicCounter
from promptsieve.strategies.logs import LogCompressor

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from logging_workloads import logger_log


@pytest.mark.parametrize("style", ["logback", "spring", "python", "python-name", "python-logger-first"])
def test_common_logger_does_not_connect_unrelated_lines(style):
    source, essential = logger_log(style, 1000)
    result = optimize(source, counter=HeuristicCounter(), cache=False)
    output = result.best.text
    delivered = output.splitlines()
    assert result.best.name == "logs"
    assert result.best.tokens < result.original_tokens / 10
    assert all(line in delivered for line in essential)
    assert delivered.index(essential[1]) < delivered.index(essential[2])
    assert "partition item 700 " not in output
    assert LogCompressor.verify(source, output) == []
    assert essential[0] in LogCompressor.verify(source, output.replace(essential[0] + "\n", ""))


@pytest.mark.parametrize("style", ["logback", "spring", "python-name"])
def test_frequent_request_identity_is_not_dropped_like_logging_metadata(style):
    source, essential = logger_log(style, 1000, shared_request=True)
    # Every record belongs to the failing request. Retaining this component is
    # intentional; a frequency cutoff would silently remove potentially useful evidence.
    output = LogCompressor().apply(source)
    assert all(line in set(output.splitlines()) for line in essential)
    assert "partition item 700 " in output
    assert LogCompressor.verify(source, output) == []


def test_dotted_class_in_message_still_links_meaningful_bindings():
    source, _ = logger_log("spring", 1000)
    lines = source.splitlines()
    lines[80] = lines[80].split(" : ")[0] + " : component org.project.engine.Handler configured mode=serial"
    lines[800] = lines[800].split(" : ")[0] + " : ERROR: org.project.engine.Handler rejected invocation"
    original = "\n".join(lines) + "\n"
    output = LogCompressor().apply(original)
    assert lines[80] in output.splitlines()
    assert lines[800] in output.splitlines()
    assert "partition item 700 " not in output
    assert len(output) < len(original) / 10


def test_logger_named_exception_resolver_does_not_make_info_lines_diagnostics():
    source, essential = logger_log("logback", 1000)
    source = source.replace("org.river.dispatch.QueueWorker", "com.platform.ExceptionResolver")
    essential = [line.replace("org.river.dispatch.QueueWorker", "com.platform.ExceptionResolver") for line in essential]
    output = LogCompressor().apply(source)
    assert all(line in output.splitlines() for line in essential)
    assert len(output) < len(source) / 10


def test_json_logger_metadata_and_application_name_are_distinct():
    records = [{"level": "INFO", "logger": "com.platform.ExceptionResolver", "thread": "worker-4",
                "message": f"processed item {i}"} for i in range(1000)]
    records[60].update(request_id="req_9f3a1b", name="org.application.customer", message="assigned account acct-781")
    records[800].update(level="ERROR", request_id="req_9f3a1b", message="dispatch terminated")
    rows = [json.dumps(record) for record in records]
    source = "\n".join(rows) + "\n"
    output = LogCompressor().apply(source)
    assert rows[60] in output.splitlines() and rows[800] in output.splitlines()
    assert rows[700] not in output.splitlines()
    assert len(output) < len(source) / 10
    assert LogCompressor.verify(source, output) == []


@pytest.mark.parametrize("encoding", ["text", "json"])
def test_python_logger_prefix_preserves_deep_traceback_indentation(encoding):
    source, _ = logger_log("python-name", 1000)
    rows = source.splitlines()
    trace = ["Traceback (most recent call last):"]
    for i in range(12):
        trace += [f'  File "/app/task{i}.py", line {i + 1}, in run', "    run_next()"]
    trace += ["KeyError: 'account_key'", "During handling of the above exception, another exception occurred:",
              "Traceback (most recent call last):", '  File "/app/main.py", line 90, in main',
              "    run()", "RuntimeError: task aborted"]
    logged = []
    for line in trace:
        level = "INFO" if line.startswith(" ") else "ERROR"
        logged.append(json.dumps({"level": level, "logger": "com.product.tasks.Runner", "message": line})
                      if encoding == "json" else "2026-11-24T09:00:00Z " + level + " com.product.tasks.Runner: " + line)
    rows[800:800] = logged
    original = "\n".join(rows) + "\n"
    output = LogCompressor().apply(original)
    assert all(line in output.splitlines() for line in logged)
    assert len(output) < len(original) / 5


def test_mdc_correlation_field_survives_header_metadata_filtering():
    rows = [f"2026-11-24T09:00:00Z INFO [worker-4 request_id=req_9f3a1b] com.product.Worker - checkpoint {i}" for i in range(400)]
    rows[-1] = "2026-11-24T09:00:00Z ERROR [worker-4 request_id=req_9f3a1b] com.product.Worker - invocation terminated"
    source = "\n".join(rows) + "\n"
    delivered = set(LogCompressor().apply(source).splitlines())
    assert all(line in delivered for line in rows)


@pytest.mark.parametrize("layout", ["clock-thread-level", "thread-level", "clock-level-thread"])
def test_time_only_and_bracket_first_logging_envelopes(layout):
    def prefix(level):
        if layout == "clock-thread-level":
            return f"12:34:56.123 [worker-4] {level} org.library.ExceptionResolver - "
        if layout == "clock-level-thread":
            return f"12:34:56.123 {level} [worker-4] org.library.ExceptionResolver - "
        return f"[worker-4] {level} org.library.ExceptionResolver - "
    rows = [prefix("INFO") + f"processed item {i}" for i in range(1000)]
    rows[50] = prefix("INFO") + "request req_9c8b7a belongs to group teal"
    rows[800] = prefix("ERROR") + "request req_9c8b7a aborted"
    source = "\n".join(rows) + "\n"
    output = LogCompressor().apply(source)
    assert rows[50] in output.splitlines() and rows[800] in output.splitlines()
    assert len(output) < len(source) / 10
    assert LogCompressor.verify(source, output) == []


@pytest.mark.parametrize("style", ["logback", "spring", "python-name", "python-logger-first"])
def test_echoed_commands_inside_logging_envelopes_are_retained(style):
    source, _ = logger_log(style, 1000)
    rows = source.splitlines()
    rows[100] = rows[100].split("Processed", 1)[0] + "$ python -m jobs.check --dry-run"
    original = "\n".join(rows) + "\n"
    output = LogCompressor().apply(original)
    assert rows[100] in output.splitlines()
    assert len(output) < len(original) / 10
    assert LogCompressor.verify(original, output) == []


def test_spring_exception_and_java_frames_remain_verbatim():
    source, _ = logger_log("spring", 1000)
    rows = source.splitlines()
    trace = ["java.lang.IllegalStateException: dispatch aborted"]
    trace += [f"\tat com.product.Dispatcher.step{i}(Dispatcher.java:{i + 20})" for i in range(16)]
    trace += ["Caused by: java.net.ConnectException: connection refused",
              "\tat com.product.Transport.open(Transport.java:87)"]
    rows[801:801] = trace
    original = "\n".join(rows) + "\n"
    output = LogCompressor().apply(original)
    assert all(line in output.splitlines() for line in trace)
    assert len(output) < len(original) / 10
    assert LogCompressor.verify(original, output) == []
