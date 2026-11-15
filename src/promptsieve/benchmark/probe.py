"""Instrumentation around the production integrations, emitting no raw logs.

Used both by deterministic replay and opt-in agents. Trace data is local
evidence of emission, not proof that a host accepted a Claude hook response.
"""
from __future__ import annotations

import io
import json
import os
import shlex
import subprocess
import sys
import time
from pathlib import Path

from .observe import Counter, eligibility, observation


def append_trace(row, env):
    path = Path(env["PROMPTSIEVE_BENCH_TRACE"])
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(row, sort_keys=True)+"\n")


def hook(payload, env, counter):
    from ..integrations.claude_hook import main
    before = payload.get("tool_response") or {}
    start = time.perf_counter()
    output = io.StringIO()
    main(io.StringIO(json.dumps(payload)), output, env)
    seconds = time.perf_counter()-start
    response = json.loads(output.getvalue()) if output.getvalue() else None
    after = response["hookSpecificOutput"]["updatedToolOutput"] if response else before
    command = (payload.get("tool_input") or {}).get("command", "")
    out, err = before.get("stdout", ""), before.get("stderr", "")
    if not isinstance(out,str) or not isinstance(err,str):
        return output.getvalue(), None
    # JSON serialization is only a request estimate: hosts choose their own
    # tool-result framing. It includes all metadata and the storage footer.
    combined = lambda r: r.get("stdout", "") + ("\n"+r["stderr"] if r.get("stderr") else "")
    row = observation(combined(before), combined(after), counter, command, hook=True,
        integration="claude-hook", emitted=bool(response), evidence="hook_response_emitted",
        tool_use_id=payload.get("tool_use_id"),
        overhead_seconds=seconds,
        raw_serialized_tokens=counter.count(json.dumps(before, ensure_ascii=False, sort_keys=True)),
        visible_serialized_tokens=counter.count(json.dumps(after, ensure_ascii=False, sort_keys=True)))
    eligible = [eligibility(s,command,True) for s in (out,err)]
    if not any(e[0] for e in eligible):
        row.update(eligible=False, reason=eligible[0][1])
    if str(env.get("PROMPTSIEVE_HOOK", "")).lower() == "off":
        row["reason"] = "disabled"
    if (payload.get("tool_name") != "Bash" or before.get("isImage")
            or (payload.get("tool_input") or {}).get("run_in_background")
            or payload.get("hook_event_name", "PostToolUse") != "PostToolUse"):
        row.update(eligible=False, reason="unsupported_tool_event_image_or_background")
    return output.getvalue(), row


def wrapper(argv, env, counter, compress=True):
    from ..integrations import run as production
    captured = {}
    original_run = subprocess.run

    def measured_run(*args, **kwargs):
        start = time.perf_counter()
        kwargs["env"] = dict(os.environ, PROMPTSIEVE_BENCH_NESTED="1")
        completed = original_run(*args, **kwargs)
        captured.update(raw=completed.stdout, seconds=time.perf_counter()-start,
                        exit_code=completed.returncode)
        return completed

    output = io.BytesIO()
    start = time.perf_counter()
    if compress:
        # This process is single-purpose and single-threaded. Execute the
        # production wrapper unchanged, tapping its already captured stdout.
        production.subprocess.run = measured_run
        try:
            code = production.run_command(argv, out=output, env=env)
        finally:
            production.subprocess.run = original_run
        visible = output.getvalue()
    else:
        completed = measured_run(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        visible = completed.stdout
        code = completed.returncode if completed.returncode >= 0 else 128-completed.returncode
    total = time.perf_counter()-start
    before = captured.get("raw", visible).decode("utf-8", "replace")
    after = visible.decode("utf-8", "replace")
    base_command = shlex.join(argv)
    visible_command = "prompt-sieve run -- "+base_command if compress else base_command
    row = observation(before, after, counter, integration="codex-wrapper",
        evidence="wrapper_stdout_emitted", emitted=True, exit_code=code,
        overhead_seconds=max(0,total-captured.get("seconds",total)),
        command_seconds=captured.get("seconds"),
        raw_serialized_tokens=counter.count(json.dumps(dict(command=base_command,output=before,exit_code=code),ensure_ascii=False)),
        visible_serialized_tokens=counter.count(json.dumps(dict(command=visible_command,output=after,exit_code=code),ensure_ascii=False)))
    if not compress:
        row["reason"] = "disabled"
    return code, visible, row


def main():
    env = os.environ
    kind, *args = sys.argv[1:]
    counter = Counter(env.get("PROMPTSIEVE_BENCH_COUNTER", "heuristic"))
    if kind == "hook":
        output, row = hook(json.load(sys.stdin), env, counter)
        if row:
            append_trace(row, env)
        sys.stdout.write(output)
        return 0
    if args[:1] == ["--"]:
        args = args[1:]
    code, visible, row = wrapper(args, env, counter,
        compress=kind == "wrapper" and env.get("PROMPTSIEVE_BENCH_ARM") != "baseline")
    if env.get("PROMPTSIEVE_BENCH_NESTED") != "1" and env.get("PROMPTSIEVE_BENCH_INTEGRATION") != "claude-hook":
        append_trace(row, env)
    sys.stdout.buffer.write(visible)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
