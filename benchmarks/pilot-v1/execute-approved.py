"""Execution-only supervisor for the explicitly approved pilot; frozen source stays unchanged.

Compared with the preparation launcher, inspect every terminal error and every
completed attempt before allowing another session. Never retry a model request,
relaunch an attempt, substitute a provider/model, or fill in missing usage.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import selectors
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
from promptsieve.benchmark import harness as h
from promptsieve.benchmark.report import write_reports

APPROVED_SHA='c7544af608e2db20849c9cd037144a9b3387d6d3a091abe4bcd761effe07030c'
OUTPUT=ROOT/'benchmark-results/pilot-v1/live'
EVIDENCE=Path('/tmp/benchmark-results/promptsieve-pilot-v1-live-evidence')
LEDGER=ROOT/'benchmark-results/pilot-v1/execution-ledger.json'
CONTROL=ROOT/'benchmark-results/pilot-v1/execution-control.json'
started=[]
stop_reason=None
original_execute=h.execute


class StopPilot(RuntimeError):
    pass


def write_json(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_name(path.name+'.tmp')
    temporary.write_text(json.dumps(value,indent=2)+'\n',encoding='utf-8')
    os.replace(temporary,path)


def ledger():
    write_json(LEDGER,dict(approved_plan_sha256=APPROVED_SHA,maximum_sessions=10,
        sessions_started=len(started),attempts=started,stop_reason=stop_reason,
        core_source_sha256=h.implementation_hash()))


def kill_group(process):
    if process.poll() is None:
        try: os.killpg(process.pid,signal.SIGKILL)
        except ProcessLookupError: pass


def inspect_event(line):
    try: value=json.loads(line)
    except ValueError: return 'malformed Codex JSONL event'
    if not isinstance(value,dict): return 'malformed Codex JSONL event'
    kind=value.get('type')
    if kind in ('error','turn.failed'):
        return 'Codex reported a terminal error; no retry or further session authorized'
    # A model field, when supplied at the protocol level, must match the request.
    if value.get('model') and value['model']!='gpt-6.1-terra':
        return 'unexpected model reported at the protocol level'
    if kind=='turn.completed':
        usage=value.get('usage') or {}
        if any(not isinstance(usage.get(k),int) or isinstance(usage.get(k),bool) or usage[k]<0
               for k in ('input_tokens','output_tokens','cached_input_tokens')):
            return 'required provider input/output/cached usage missing or malformed'
    return None


def guarded_execute(argv,cwd,env,timeout,stdin=None):
    global stop_reason
    if argv[:2]!=['codex','exec']:
        return original_execute(argv,cwd,env,timeout,stdin)
    if stop_reason: raise StopPilot(stop_reason)
    if len(started)>=10: raise StopPilot('maximum ten sessions reached')
    if timeout!=180 or argv[argv.index('--model')+1]!='gpt-6.1-terra':
        raise StopPilot('approved model or timeout mismatch')
    if 'forced_login_method="chatgpt"' not in argv:
        raise StopPilot('ChatGPT-only authentication guard missing')
    if any(env.get(k) for k in ('OPENAI_API_KEY','CODEX_API_KEY','OPENAI_BASE_URL','OPENAI_API_BASE')):
        raise StopPilot('unexpected API key or endpoint environment')
    started.append(dict(index=len(started)+1,started_utc=datetime.now(timezone.utc).isoformat(),
        status='starting',command_sha256=hashlib.sha256(json.dumps(argv).encode()).hexdigest()))
    ledger()
    print(f"Starting approved session {len(started)}/10",flush=True)
    out_chunks=[];err_chunks=[];pending=b'';timed=False
    begin=time.monotonic()
    with subprocess.Popen(argv,cwd=cwd,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE,start_new_session=True) as process:
        process.stdin.write(stdin or b'');process.stdin.close()
        selector=selectors.DefaultSelector()
        selector.register(process.stdout,selectors.EVENT_READ,'stdout')
        selector.register(process.stderr,selectors.EVENT_READ,'stderr')
        while selector.get_map():
            if time.monotonic()-begin>=timeout and not timed:
                timed=True;kill_group(process)
            for key,_ in selector.select(.2):
                chunk=os.read(key.fileobj.fileno(),65536)
                if not chunk:
                    selector.unregister(key.fileobj)
                    continue
                if key.data=='stdout':
                    out_chunks.append(chunk);pending+=chunk
                    while b'\n' in pending:
                        line,pending=pending.split(b'\n',1)
                        if line.strip():
                            reason=inspect_event(line)
                            if reason:
                                stop_reason=stop_reason or reason
                                kill_group(process)
                else:
                    err_chunks.append(chunk)
                    lower=chunk.lower()
                    if any(marker in lower for marker in (b'reconnecting...',b'retrying request',b'retrying stream')):
                        stop_reason=stop_reason or 'CLI retry/reconnect reported; pilot stopped without relaunch'
                        kill_group(process)
            if stop_reason:
                kill_group(process)
        selector.close()
        code=process.wait()
    if pending.strip():
        stop_reason=stop_reason or inspect_event(pending)
    if timed: stop_reason=stop_reason or 'session reached its 180-second timeout; no further session started'
    started[-1].update(status='finished',exit_code=code,timed_out=timed,
                        local_process_seconds=time.monotonic()-begin)
    ledger()
    return code,b''.join(out_chunks),b''.join(err_chunks),timed


def progress(message):
    global stop_reason
    print(message,flush=True)
    if not (OUTPUT/'results.json').exists(): return
    data=json.loads((OUTPUT/'results.json').read_text())
    record=data['records'][-1]
    usage=record.get('usage') or {}
    if not usage.get('reported') or any(usage.get(k) is None for k in
            ('input_tokens','output_tokens','cached_input_tokens')):
        stop_reason=stop_reason or 'required provider input/output/cached usage unavailable'
    if not record['check'].get('immutable_files_ok'):
        stop_reason=stop_reason or 'immutable task files changed; benchmark safety check failed'
    if record['arm']=='optimized' and not record['expected_unchanged'] and not any(
            t['changed'] and t['evidence']=='model_visible_transcript' for t in record['trace']):
        stop_reason=stop_reason or 'optimized model-visible compression unverified'
    if h.implementation_hash()!=plan['implementation_sha256']:
        stop_reason=stop_reason or 'frozen benchmark/compressor source changed during execution'
    if stop_reason:
        data['stop_reason']=stop_reason
        write_json(OUTPUT/'results.json',data)
        ledger()
        raise StopPilot(stop_reason)


if __name__=='__main__':
    plan=json.loads((ROOT/'benchmarks/pilot-v1/plan.json').read_text())
    h.validate_plan(plan)
    if plan['plan_sha256']!=APPROVED_SHA:
        raise SystemExit('approved plan hash mismatch; no model started')
    if OUTPUT.exists() or EVIDENCE.exists() or LEDGER.exists():
        raise SystemExit('existing live artifacts: refusing any replay or overwrite')
    prices=json.loads((ROOT/'benchmarks/pilot-v1/api-prices.json').read_text())
    write_json(CONTROL,dict(approved_plan_sha256=APPROVED_SHA,
        supervisor_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        user_approval='explicit ten-session approval in conversation',
        source_changes=False,stop_checks='per event and after each attempt, before next session',
        required_usage=['input_tokens','output_tokens','cached_input_tokens'],
        retry_policy='zero harness retries/relaunches; terminate first reported retry/error',
        builtin_provider_retry_override='read-only config test rejected reserved-provider overrides; no custom provider substituted',
        monetary_cap=None,api_key_fallback=False,purchases=False,claude_sessions=0))
    h.execute=guarded_execute
    try:
        data=h.run_plan(plan,OUTPUT,approve_agent_runs=True,isolated_host_confirmed=True,
                        prices=prices,progress=progress,evidence_dir=EVIDENCE)
    except StopPilot as exc:
        stop_reason=stop_reason or str(exc)
        data=json.loads((OUTPUT/'results.json').read_text()) if (OUTPUT/'results.json').exists() else None
    except Exception as exc:
        stop_reason=f'pilot execution/preflight failure ({type(exc).__name__})'
        data=json.loads((OUTPUT/'results.json').read_text()) if (OUTPUT/'results.json').exists() else None
        write_json(ROOT/'benchmark-results/pilot-v1/execution-failure.json',dict(
            error_type=type(exc).__name__,sessions_started=len(started),message=str(exc)[:500]))
    if data is not None:
        if stop_reason: data['stop_reason']=stop_reason
        data['execution_control']=json.loads(CONTROL.read_text())
        data['sessions_started']=len(started)
        write_json(OUTPUT/'results.json',data)
        write_reports(data,OUTPUT)
    ledger()
    (ROOT/'benchmark-results/pilot-v1/live-evidence-location.txt').write_text(str(EVIDENCE)+'\n')
    print(json.dumps(dict(sessions_started=len(started),stop_reason=stop_reason,
                         records=len(data['records']) if data else 0)),flush=True)
