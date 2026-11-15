"""Activation-v2's mandatory diagnostic entrypoint, identical in both clones.

The controller selects the arm; the agent never selects a compressor command.
No configuration means refusal, rather than an unnoticed pass-through run.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from ..integrations.run import run_command
from .observe import Counter, observation

PROTOCOL = "activation-v2"
MARKERS = ("FAILED tests/test_public.py::test_regression", "AssertionError",
           "1 failed", "120 passed", "121 passed")


def sha(value):
    return hashlib.sha256(value).hexdigest()


def deliver(argv, env, counter):
    arm = env.get("PROMPTSIEVE_BENCH_ARM")
    if env.get("PROMPTSIEVE_BENCH_PROTOCOL") != PROTOCOL or arm not in ("baseline", "optimized"):
        raise ValueError("activation-v2 requires an explicit protocol and arm")
    captured = {}
    start = time.perf_counter()
    if arm == "optimized":
        output = io.BytesIO()
        code = run_command(argv, out=output, env=env, observer=captured.update)
        visible = output.getvalue()
        if not captured:
            raise RuntimeError("production wrapper did not produce telemetry")
    else:
        try:
            proc = subprocess.run(argv, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            code = proc.returncode if proc.returncode >= 0 else 128-proc.returncode
            visible = proc.stdout
        except (FileNotFoundError, PermissionError) as exc:
            code = 127 if isinstance(exc, FileNotFoundError) else 126
            visible = b"activation-v2: command unavailable\n"
        captured = dict(original=visible, visible=visible, exit_code=code, raw_path=None,
                        disposition="baseline_passthrough", command_seconds=time.perf_counter()-start,
                        compression_seconds=0)
    delivery_seconds = time.perf_counter()-start
    original = captured["original"]
    before, after = original.decode("utf-8", "replace"), visible.decode("utf-8", "replace")
    raw_path = captured["raw_path"]
    recovery_verified = bool(raw_path and Path(raw_path).is_file() and not Path(raw_path).is_symlink()
                             and Path(raw_path).read_bytes() == original)
    required = [m for m in MARKERS if m in before]
    row = observation(before, after, counter, integration="codex-wrapper",
        protocol=PROTOCOL, route="production_wrapper" if arm == "optimized" else "baseline_passthrough",
        arm=arm, disposition=captured["disposition"], exit_code=code,
        original_bytes_sha256=sha(original), delivered_bytes_sha256=sha(visible),
        recovery_verified=recovery_verified, required_markers=required,
        diagnostics_preserved=all(m in after for m in required),
        overhead_seconds=max(0, delivery_seconds-captured["command_seconds"]),
        compression_seconds=captured["compression_seconds"], command_seconds=captured["command_seconds"],
        evidence="local_process_stdout", emitted=True,
        raw_serialized_tokens=None, visible_serialized_tokens=None)
    row["reason"] = captured["disposition"] if row["eligible"] else row["reason"]
    return code, visible, row


def main():
    args = sys.argv[1:]
    if args[:1] == ["--"]:
        args = args[1:]
    if not args:
        sys.stderr.write("activation-v2: diagnostic command required\n")
        return 64
    code, visible = None, None
    try:
        # Check telemetry storage before running a command. A failed recorder
        # cannot masquerade as a valid baseline or optimized measurement.
        path = Path(os.environ["PROMPTSIEVE_BENCH_TRACE"])
        with path.open("a", encoding="utf-8") as stream:
            code, visible, row = deliver(args, os.environ,
                Counter(os.environ.get("PROMPTSIEVE_BENCH_COUNTER", "heuristic")))
            stream.write(json.dumps(row, sort_keys=True) + "\n")
            stream.flush()
        sys.stdout.buffer.write(visible)
        sys.stdout.buffer.flush()
        return code
    except (OSError, ValueError, KeyError, RuntimeError) as exc:
        sys.stderr.write("activation-v2 delivery FAILED: " + type(exc).__name__ + "\n")
        if visible is not None:
            # Preserve the command's status/output even if writing telemetry
            # failed after execution. Missing telemetry invalidates the run.
            sys.stdout.buffer.write(visible)
            return code
        return 74


if __name__ == "__main__":
    raise SystemExit(main())
