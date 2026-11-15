"""Two-session activation supervisor. Requires new explicit approval to run.

No authentication, CLI, subprocess or remote call occurs on import.
"""
from __future__ import annotations

import argparse
import json
import os
import selectors
import signal
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

from . import harness as h
from .activation import stop_reason
from .delivery import PROTOCOL
from .report import write_reports


def event_error(line):
    try:
        event = json.loads(line)
    except ValueError:
        return "malformed Codex JSONL"
    if not isinstance(event, dict):
        return "malformed Codex event"
    if event.get("type") in ("error", "turn.failed"):
        return "Codex reported error/failure"
    if event.get("model") and event["model"] != "gpt-6.1-terra":
        return "unexpected model"
    if event.get("type") == "turn.completed":
        usage = event.get("usage") or {}
        if not isinstance(usage, dict):
            return "malformed provider usage"
        if any(not isinstance(usage.get(k), int) or isinstance(usage[k], bool) or usage[k] < 0
               for k in ("input_tokens", "output_tokens", "cached_input_tokens")):
            return "required provider usage missing"
    return None


class Supervisor:
    def __init__(self, plan, ledger):
        self.plan, self.ledger = plan, Path(ledger)
        self.started, self.reason = [], None
        self.original_execute = h.execute

    def save(self):
        self.ledger.write_text(json.dumps(dict(plan_sha256=self.plan["plan_sha256"],
            maximum_sessions=2, attempts=self.started, stop_reason=self.reason), indent=2)+"\n")

    def execute(self, argv, cwd, env, timeout, stdin=None):
        if argv[:2] != ["codex", "exec"]:
            return self.original_execute(argv,cwd,env,timeout,stdin)
        if self.reason or len(self.started) >= 2:
            raise RuntimeError("activation supervisor stopped; refusing another session")
        if (timeout != 180 or argv[argv.index("--model")+1] != "gpt-6.1-terra"
                or 'forced_login_method="chatgpt"' not in argv
                or env.get("PROMPTSIEVE_BENCH_PROTOCOL") != PROTOCOL
                or any(env.get(k) for k in ("OPENAI_API_KEY", "CODEX_API_KEY", "OPENAI_BASE_URL", "OPENAI_API_BASE"))):
            raise ValueError("reviewed execution/authentication settings differ")
        h.validate_plan(self.plan)
        self.started.append(dict(index=len(self.started)+1, started_utc=datetime.now(timezone.utc).isoformat()))
        self.save()
        stdout, stderr, pending, timed = [], [], b"", False
        start = time.monotonic()
        with subprocess.Popen(argv,cwd=cwd,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE,start_new_session=True) as process:
            def kill():
                try:
                    os.killpg(process.pid,signal.SIGKILL)
                except ProcessLookupError:
                    pass
            process.stdin.write(stdin or b"")
            process.stdin.close()
            with selectors.DefaultSelector() as selector:
                selector.register(process.stdout,selectors.EVENT_READ,"stdout")
                selector.register(process.stderr,selectors.EVENT_READ,"stderr")
                while selector.get_map():
                    if time.monotonic()-start >= timeout:
                        timed = True
                        self.reason = self.reason or "180-second timeout"
                    if self.reason:
                        kill()
                    for key, _ in selector.select(.1):
                        chunk = os.read(key.fileobj.fileno(),65536)
                        if not chunk:
                            selector.unregister(key.fileobj)
                            continue
                        if key.data == "stdout":
                            stdout.append(chunk)
                            pending += chunk
                            while b"\n" in pending:
                                line, pending = pending.split(b"\n",1)
                                if line.strip():
                                    self.reason = self.reason or event_error(line)
                        else:
                            stderr.append(chunk)
                            # Retain a tail across chunk boundaries so a split
                            # retry/billing warning cannot evade the guard.
                            tail = b"".join(stderr[-4:]).lower()
                            if any(m in tail for m in (b"reconnecting", b"retrying request", b"retrying stream",
                                b"insufficient credits", b"top-up", b"usage limit", b"api key authentication")):
                                self.reason = self.reason or "retry, allowance or unexpected billing/auth warning"
                code = process.wait()
        if pending.strip():
            self.reason = self.reason or event_error(pending)
        self.started[-1].update(exit_code=code,timed_out=timed,wall_seconds=time.monotonic()-start)
        self.save()
        return code,b"".join(stdout),b"".join(stderr),timed


def launch(plan, output, evidence, approved=False, approved_sha=None, prices=None):
    # Gate before any CLI, authentication read, filesystem creation or model.
    if not approved or approved_sha != plan.get("plan_sha256"):
        raise ValueError("new explicit two-session approval and exact reviewed plan SHA are required")
    h.validate_plan(plan)
    if plan.get("suite") != PROTOCOL or plan.get("approval_scope",{}).get("max_sessions") != 2:
        raise ValueError("not the reviewed two-session activation plan")
    output, evidence = Path(output), Path(evidence)
    ledger = output.with_name(output.name+"-execution-ledger.json")
    if output.exists() or evidence.exists() or ledger.exists():
        raise ValueError("existing evidence or ledger: refusing replay or overwrite")
    output.parent.mkdir(parents=True,exist_ok=True)
    with ledger.open("x") as stream:
        stream.write("{}\n")
    ledger.chmod(0o600)
    supervisor = Supervisor(plan,ledger)
    def progress(message):
        print(message,flush=True)
        if (output/"results.json").exists():
            data = json.loads((output/"results.json").read_text())
            supervisor.reason = supervisor.reason or stop_reason(data["records"][-1])
            supervisor.save()
            if supervisor.reason:
                raise RuntimeError(supervisor.reason)
    h.execute = supervisor.execute
    data = None
    try:
        data = h.run_plan(plan,output,approve_agent_runs=True,isolated_host_confirmed=True,
                          prices=prices,progress=progress,evidence_dir=evidence)
    except Exception as exc:
        supervisor.reason = supervisor.reason or "execution/preflight failed: " + type(exc).__name__
        if (output/"results.json").exists():
            data = json.loads((output/"results.json").read_text())
    finally:
        h.execute = supervisor.original_execute
        supervisor.save()
    if data is not None:
        data["sessions_started"] = len(supervisor.started)
        if supervisor.reason:
            data["stop_reason"] = supervisor.reason
        (output/"results.json").write_text(json.dumps(data,indent=2)+"\n")
        write_reports(data,output)
    return dict(passed=bool(data and len(data["records"])==2 and not supervisor.reason
                            and all(r["success"] for r in data["records"])),
                sessions_started=len(supervisor.started), stop_reason=supervisor.reason)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan")
    parser.add_argument("--output",required=True)
    parser.add_argument("--evidence-dir",required=True)
    parser.add_argument("--approve-agent-runs",action="store_true")
    parser.add_argument("--approved-plan-sha256")
    parser.add_argument("--prices")
    args = parser.parse_args(argv)
    try:
        plan = json.loads(Path(args.plan).read_text())
        result = launch(plan,args.output,args.evidence_dir,args.approve_agent_runs,
                        args.approved_plan_sha256,json.loads(Path(args.prices).read_text()) if args.prices else None)
        print(json.dumps(result))
        return 0 if result["passed"] else 1
    except (ValueError,OSError) as exc:
        parser.exit(2,"activation-v2: " + str(exc) + "\n")


if __name__ == "__main__":
    raise SystemExit(main())
