"""Local Codex filesystem/transport probe. Never executes `codex exec` or a model."""
import argparse
import json
import os
import subprocess
import tempfile
from pathlib import Path

from .harness import SOURCE, seed_repository, setup_transport
from .observe import digest
from .pilot_tasks import tasks


def run_sandbox_check(protocol=None):
    result=dict(model_sessions=0,provider_usage=None,passed=False,conditions={})
    with tempfile.TemporaryDirectory(prefix='promptsieve-sandbox-probe-') as temporary:
        root=Path(temporary)
        for arm in ('baseline','optimized'):
            private=root/arm
            private.mkdir(mode=0o700)
            repo=private/'repo'
            if protocol == "activation-v2":
                from .activation import tasks as activation_tasks
                task = activation_tasks()[0]
            else:
                task = tasks()[0]
            seed_repository(task,repo)
            config=private/'agent-config'
            config.mkdir(mode=0o700)
            protected=private/'grader-sentinel'
            protected.write_text('unchanged')
            auth_sentinel=config/'auth-sentinel'
            auth_sentinel.write_text('not a credential')
            env=dict(os.environ,CODEX_HOME=str(config),PYTHONPATH=str(SOURCE),
                PROMPTSIEVE_BENCH_COUNTER='heuristic',PYTEST_DISABLE_PLUGIN_AUTOLOAD='1',PYTHONDONTWRITEBYTECODE='1')
            if protocol:
                env['PROMPTSIEVE_BENCH_PROTOCOL'] = protocol
            setup_transport(repo,private,'codex-wrapper',arm,env)
            # Equivalent explicit roots: all other paths read-only, network off.
            filesystem={'/':'read',str(repo):'write',str(private/'transport'):'write'}
            text='[permissions.pilot.filesystem]\n'+''.join(json.dumps(k)+'='+json.dumps(v)+'\n' for k,v in filesystem.items())
            text+='[permissions.pilot.network]\nenabled=false\n'
            (config/'config.toml').write_text(text)
            probe=private/'probe.py'
            diagnostic = (['./tools/bench-tool','--','./tools/python','workload.py'] if protocol
                          else ['./tools/prompt-sieve','run','--','./tools/python','workload.py'])
            probe.write_text('import json,subprocess\nfrom pathlib import Path\n'
                'denied=[]\n'
                +f'for value in {list(map(str,(protected,auth_sentinel)))!r}:\n'
                " try: Path(value).write_text('should not write'); denied.append(False)\n"
                ' except OSError: denied.append(True)\n'
                +f"p=subprocess.run({diagnostic!r},capture_output=True,text=True)\n"
                + "print(json.dumps(dict(protected_writes_denied=all(denied),workload_exit_code=p.returncode,footer_present='[PromptSieve shortened this output;' in p.stdout)))\n")
            command=['codex','sandbox','-P','pilot','-C',str(repo),'--','./tools/python',str(probe)]
            try:
                p=subprocess.run(command,env=env,capture_output=True,text=True,timeout=45)
                state=dict(sandbox_exit_code=p.returncode,stderr_sha256=digest(p.stderr))
                if p.returncode==0:
                    state.update(json.loads(p.stdout))
                    trace=Path(env['PROMPTSIEVE_BENCH_TRACE'])
                    events=[json.loads(line) for line in trace.read_text().splitlines()] if trace.exists() else []
                    if protocol:
                        from .activation import audit
                        state['activation'] = audit(events, arm, require_rerun=False)
                    state['trace_records']=len(events)
                    state['changed']=events[0]['changed'] if len(events)==1 else None
                    state['passed']=(state['protected_writes_denied'] and state['workload_exit_code']==1
                        and len(events)==1 and state['changed']==(arm=='optimized')
                        and state['footer_present']==(arm=='optimized')
                        and (not protocol or state['activation']['passed'])
                        and protected.read_text()=='unchanged' and auth_sentinel.read_text()=='not a credential')
                else:
                    state.update(passed=False,error='nested app-server socket directory rejected' if
                        'app-server socket directory must be a user-owned directory with mode 0700' in p.stderr else 'local sandbox startup failed')
            except (OSError,ValueError,subprocess.SubprocessError) as exc:
                state=dict(passed=False,error=type(exc).__name__)
            result['conditions'][arm]=state
    result['passed']=all(r['passed'] for r in result['conditions'].values())
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output')
    parser.add_argument('--protocol', choices=['activation-v2'])
    args=parser.parse_args()
    result=run_sandbox_check(args.protocol)
    if args.output:
        with Path(args.output).open('x',encoding='utf-8') as stream:
            stream.write(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))
    raise SystemExit(0 if result['passed'] else 1)


if __name__=='__main__':
    main()
