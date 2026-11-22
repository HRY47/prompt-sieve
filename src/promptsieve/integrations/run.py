"""`prompt-sieve run -- COMMAND ...`: run a command and shorten noisy output.

Works with any agent (Codex, Claude Code without the plugin, scripts):

* the command runs without a shell, with stdout and stderr merged in order;
* its exit status is returned unchanged, so test failures still fail;
* short or non-log output is passed through byte for byte;
* when output is shortened, the original bytes are saved privately first and
  the footer says where; if they cannot be saved, the original output is
  printed unshortened;
* if compression fails for any reason, the original output is printed
  unshortened. The command has already run, so its output and exit status
  must reach the caller whatever happens afterwards.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import BinaryIO, Callable, List, Mapping, Optional

from ..errors import UsageError
from .rawlog import save_raw
from .shrink import DEFAULT_MIN_CHARS, count_lines, footer, shrink


def run_command(argv: List[str], min_chars: int = DEFAULT_MIN_CHARS, save: bool = True,
                out: Optional[BinaryIO] = None, env: Mapping[str, str] = os.environ,
                observer: Optional[Callable[[dict], None]] = None) -> int:
    if argv and argv[0] == "--":
        argv = argv[1:]
    if not argv:
        raise UsageError("run needs a command, for example: prompt-sieve run -- pytest -q")
    out = out or sys.stdout.buffer
    executable = shutil.which(argv[0], path=env.get("PATH")) or argv[0]
    start = time.perf_counter()
    try:
        proc = subprocess.run([executable, *argv[1:]], stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, env=dict(env))
    except FileNotFoundError:
        visible = b"prompt-sieve run: command not found\n"
        out.write(visible)
        out.flush()
        if observer is not None:
            observer(dict(original=visible, visible=visible, exit_code=127, raw_path=None,
                          disposition="execution_error", command_seconds=time.perf_counter()-start,
                          compression_seconds=0))
        return 127
    except PermissionError:
        visible = b"prompt-sieve run: command is not executable\n"
        out.write(visible)
        out.flush()
        if observer is not None:
            observer(dict(original=visible, visible=visible, exit_code=126, raw_path=None,
                          disposition="execution_error", command_seconds=time.perf_counter()-start,
                          compression_seconds=0))
        return 126
    command_seconds = time.perf_counter() - start
    compression_start = time.perf_counter()
    code = proc.returncode if proc.returncode >= 0 else 128 + (-proc.returncode)

    original = proc.stdout
    try:
        visible, raw, disposition = _shorten(original, argv, code, min_chars, save, env)
    except Exception:
        # Never let a compression defect swallow output that was already produced.
        sys.stderr.write("prompt-sieve run: compression failed; showing the output unshortened\n")
        visible, raw, disposition = original, None, "compression_fallback"
    compression_seconds = time.perf_counter() - compression_start
    out.write(visible)
    out.flush()
    if observer is not None:
        # In-process observation of the actual emitted bytes. No compression
        # logic is duplicated, and callers decide where private evidence lives.
        observer(dict(original=original, visible=visible, exit_code=code,
                      raw_path=raw, disposition=disposition,
                      command_seconds=command_seconds,
                      compression_seconds=compression_seconds))
    return code


def _shorten(original: bytes, argv: List[str], code: int, min_chars: int, save: bool,
             env: Mapping[str, str]):
    """Return (visible bytes, saved path or None, disposition)."""
    text = original.decode("utf-8", errors="replace")  # a separate copy, only for compression
    result = shrink(text, min_chars)
    raw = None
    if result.changed and save:
        raw = save_raw(original, label=Path(argv[0]).name, env=env)  # the exact bytes
        if raw is None:
            sys.stderr.write("prompt-sieve run: could not save the full output; showing it unshortened\n")
    if not result.changed or (save and raw is None):
        return original, raw, "storage_fallback" if result.changed and save else "unchanged"
    note = footer(raw, count_lines(text))
    if code:
        note = note[:-1] + f" Exit status {code}.]"
    visible = (result.text.rstrip("\n") + "\n" + note + "\n").encode("utf-8")
    return visible, raw, "compressed" if save else "compressed_without_recovery"
