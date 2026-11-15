"""Opt-in Codex PreToolUse rewriting for simple foreground diagnostics.

This is command interception, not PostToolUse output replacement. Codex must
load and trust the hook. Host hook errors can fail open; installation alone
does not prove activation. See https://developers.openai.com/codex/hooks.
"""
from __future__ import annotations

import json
import os
import shlex
import shutil
import sys
from pathlib import Path

from ..errors import UsageError
from .install import _write_new

TAG = "# promptsieve-managed-codex-v2"


def rewrite(payload, launcher=None, env=None):
    env = os.environ if env is None else env
    if os.name != "posix":
        return None, "posix_required"
    if env.get("PROMPTSIEVE_HOOK", "").lower() == "off":
        return None, "disabled"
    args = payload.get("tool_input")
    if (payload.get("hook_event_name") != "PreToolUse" or payload.get("tool_name") != "Bash"
            or not isinstance(args, dict) or not isinstance(args.get("command"), str)):
        return None, "unsupported_event_or_input"
    if args.get("run_in_background") or args.get("sandbox_permissions") == "require_escalated":
        return None, "background_or_escalated"
    command = args["command"]
    # Deliberately narrow: do not reinterpret pipelines, expansions, shell
    # control flow, redirections, exact source readers, or an existing wrapper.
    if any(c in command for c in "\n\r;&|><`$(){}*?[]~"):
        return None, "complex_shell"
    try:
        words = shlex.split(command)
    except ValueError:
        return None, "invalid_shell"
    if not words:
        return None, "empty_command"
    if any("prompt-sieve" in Path(w).name for w in words):
        return None, "already_wrapped"
    base = Path(words[0]).name
    diagnostic = (base in ("pytest", "pytest-3") or
                  (base in ("python", "python3") and words[1:3] == ["-m", "pytest"]) or
                  (base == "cargo" and words[1:2] in (["test"], ["check"])))
    if not diagnostic:
        return None, "not_supported_diagnostic"
    launcher = launcher or ([shutil.which("prompt-sieve")] if shutil.which("prompt-sieve") else None)
    if not launcher:
        return None, "wrapper_unavailable"
    updated = dict(args, command=shlex.join([*launcher, "run", "--", "/bin/sh", "-c", command]))
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse",
            "permissionDecision": "allow", "updatedInput": updated}}, "rewritten"


def main(input_stream=None, output_stream=None, env=None):
    env = os.environ if env is None else env
    output_stream = output_stream or sys.stdout
    try:
        payload = json.load(input_stream or sys.stdin)
        if not isinstance(payload, dict):
            raise ValueError("hook input must be an object")
        response, reason = rewrite(payload, env=env)
        if response:
            output_stream.write(json.dumps(response) + "\n")
        # A skip is not compression telemetry. No command, prompt or log text
        # is recorded by this hook. Production wrapper evidence is separate.
        sys.stderr.write("prompt-sieve Codex routing: " + reason + "\n")
        return 0
    except (ValueError, OSError, TypeError) as exc:
        sys.stderr.write("prompt-sieve Codex hook failed: " + type(exc).__name__ + "\n")
        return 1


def install_hook(scope="project", home=None, cwd=None, uninstall=False, dry_run=False):
    """Merge only our handler; never replace unrelated hooks or trust settings."""
    if scope not in ("user", "project"):
        raise UsageError("scope must be user or project")
    if os.name != "posix":
        raise UsageError("the Codex rewrite hook requires POSIX; use WSL or the explicit wrapper")
    base = (home or Path.home()) if scope == "user" else (cwd or Path.cwd())
    path = Path(base) / ".codex" / "hooks.json"
    for ancestor in (path, *path.parents):
        if ancestor.is_symlink():
            raise UsageError("refusing a symlink in the Codex hook destination")
    data = json.loads(path.read_text()) if path.exists() else {}
    if not isinstance(data, dict) or not isinstance(data.get("hooks", {}), dict):
        raise UsageError("Codex hooks.json must contain a hooks object")
    hooks = data.setdefault("hooks", {})
    entries = hooks.get("PreToolUse", [])
    if not isinstance(entries, list):
        raise UsageError("PreToolUse must be an array")
    remaining = []
    for entry in entries:
        if not isinstance(entry, dict) or not isinstance(entry.get("hooks", []), list):
            raise UsageError("invalid PreToolUse hook entry")
        keep = [h for h in entry.get("hooks", [])
                if not (isinstance(h, dict) and str(h.get("command", "")).endswith(TAG))]
        if keep or not entry.get("hooks"):
            remaining.append(dict(entry, hooks=keep))
    if not uninstall:
        # Pin this installation rather than relying on the shell's PATH.
        source = str(Path(__file__).resolve().parents[2])
        # The handler can find the source-backed wrapper even when its console
        # entrypoint isn't on PATH: pass that same isolated Python launcher.
        code = (f"import sys;sys.path.insert(0,{source!r});"
                "from promptsieve.integrations.codex_hook import installed_main;"
                "raise SystemExit(installed_main())")
        command = shlex.join([sys.executable, "-I", "-c", code]) + " " + TAG
        remaining.append({"matcher": "Bash", "hooks": [
            {"type": "command", "command": command, "timeout": 10}]})
    hooks["PreToolUse"] = remaining
    if not dry_run:
        path.parent.mkdir(parents=True, exist_ok=True)
        _write_new(path, json.dumps(data, indent=2) + "\n")
    return [f"{'would ' if dry_run else ''}{'remove' if uninstall else 'install'} Codex hook at {path}",
            "Project hooks require Codex trust review. Restart Codex and verify rewriting; hooks may fail open."]


def installed_main():
    """Source-pinned installer entrypoint, without requiring a PATH command."""
    source = str(Path(__file__).resolve().parents[2])
    code = f"import sys;sys.path.insert(0,{source!r});from promptsieve.cli import main;main()"
    try:
        payload = json.load(sys.stdin)
        response, reason = rewrite(payload, launcher=[sys.executable, "-I", "-c", code])
        if response:
            print(json.dumps(response))
        sys.stderr.write("prompt-sieve Codex routing: " + reason + "\n")
        return 0
    except (ValueError, OSError, TypeError, AttributeError) as exc:
        sys.stderr.write("prompt-sieve Codex hook failed: " + type(exc).__name__ + "\n")
        return 1
