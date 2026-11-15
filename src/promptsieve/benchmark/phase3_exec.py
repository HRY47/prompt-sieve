"""Approved-only bounded Codex subprocess supervisor for phase3-v1.

Importing this module does not run a CLI, read authentication or start a model.
"""
import json
import os
import selectors
import signal
import subprocess
import time
from datetime import datetime,timezone

from . import harness as h
from .activation_exec import event_error
from .delivery import PROTOCOL as DELIVERY


class Guard:
    def __init__(self,plan,output):
        self.plan,self.output=plan,output
        self.started,self.reason=[],None
        self.slots=[dict(task=p["task"],repeat=p["repeat"],arm=arm) for p in plan["schedule"] for arm in p["arms"]]
        self.path=output/"execution-ledger.json"
        with self.path.open("x") as f:
            f.write("{}\n")
        self.path.chmod(0o600)
        self.save()

    def save(self):
        self.path.write_text(json.dumps(dict(approved_plan_sha256=self.plan["plan_sha256"],
            maximum_sessions=self.plan["approval_scope"]["max_sessions"],attempts=self.started,
            stop_reason=self.reason),indent=2)+"\n")

    def preflight(self):
        # Reuse the validated version, ChatGPT login, local Plus/model catalog,
        # global-skill exclusion and model-free Codex sandbox checks.
        h.preflight_agent(dict(suite=DELIVERY,integrations=["codex-wrapper"],
            approval_scope=self.plan["approval_scope"]),True)

    def execute(self,argv,cwd,env,timeout,stdin=None):
        if self.reason or len(self.started)>=len(self.slots):
            raise RuntimeError("supervisor stopped; no further session allowed")
        slot=self.slots[len(self.started)]
        if (argv[:2]!=["codex","exec"] or timeout!=180
            or argv[argv.index("--model")+1]!=self.plan["model"]
            or 'model_reasoning_effort="medium"' not in argv or 'forced_login_method="chatgpt"' not in argv
            or 'features.hooks=false' not in argv or env.get("PROMPTSIEVE_BENCH_PROTOCOL")!=DELIVERY
            or env.get("PROMPTSIEVE_BENCH_ARM")!=slot["arm"]
            or any(env.get(k) for k in ("OPENAI_API_KEY","CODEX_API_KEY","OPENAI_BASE_URL","OPENAI_API_BASE"))):
            raise ValueError("approved settings, order or authentication changed")
        self.started.append(dict(index=len(self.started)+1,**slot,started_utc=datetime.now(timezone.utc).isoformat()))
        self.save()
        stdout,stderr,pending,err_pending=[],[],b"",b""
        timed=False
        begin=time.monotonic()
        with subprocess.Popen(argv,cwd=cwd,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,start_new_session=True) as process:
            def kill():
                try: os.killpg(process.pid,signal.SIGKILL)
                except ProcessLookupError: pass
            def inspect_stderr(line):
                if line.strip() and b"Refusing to create helper binaries under temporary dir" not in line:
                    self.reason=self.reason or "unexpected CLI stderr/auth/billing/retry warning"
            process.stdin.write(stdin or b"")
            process.stdin.close()
            with selectors.DefaultSelector() as selector:
                selector.register(process.stdout,selectors.EVENT_READ,"out")
                selector.register(process.stderr,selectors.EVENT_READ,"err")
                while selector.get_map():
                    if time.monotonic()-begin>=timeout:
                        timed=True
                        self.reason=self.reason or "180-second session timeout"
                    if self.reason:
                        kill()
                    for key,_ in selector.select(.1):
                        chunk=os.read(key.fileobj.fileno(),65536)
                        if not chunk:
                            selector.unregister(key.fileobj)
                            continue
                        if key.data=="out":
                            stdout.append(chunk)
                            pending+=chunk
                            while b"\n" in pending:
                                line,pending=pending.split(b"\n",1)
                                if line.strip(): self.reason=self.reason or event_error(line)
                        else:
                            stderr.append(chunk)
                            err_pending+=chunk
                            lower=err_pending.lower()
                            if any(w in lower for w in (b"retrying",b"reconnecting",b"billing",b"payment",b"credits",b"quota",b"usage limit",b"api key")):
                                self.reason=self.reason or "CLI reported retry/billing/allowance/authentication warning"
                            while b"\n" in err_pending:
                                line,err_pending=err_pending.split(b"\n",1)
                                inspect_stderr(line)
                code=process.wait()
        if pending.strip(): self.reason=self.reason or event_error(pending)
        inspect_stderr(err_pending)
        if code!=0: self.reason=self.reason or "CLI exited unsuccessfully"
        self.started[-1].update(exit_code=code,timed_out=timed,wall_seconds=time.monotonic()-begin)
        self.save()
        return code,b"".join(stdout),b"".join(stderr),timed
