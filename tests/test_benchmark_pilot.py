"""Five held-out pilot tasks and fail-closed preparation; never a model call."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from promptsieve.benchmark.corpus import task_suite, tasks as old_tasks
from promptsieve.benchmark.harness import (SOURCE, agent_command, make_plan, prompt_for,
    pilot_stop_reason, run_plan, seed_repository, setup_transport, validate_plan, verify)


def test_new_suite_is_disjoint_and_frozen():
    suite=task_suite('pilot-v1')
    assert len(suite)==5
    assert not {t.id for t in suite}&{t.id for t in old_tasks()}
    assert sum(t.expected_unchanged for t in suite)==1
    plan=make_plan(suite='pilot-v1',mode='agent',integrations=['codex-wrapper'],
                   model='gpt-6.1-terra',repeats=1,retries=0,timeout=180)
    assert len(plan['schedule'])*2==10
    validate_plan(plan)
    command=agent_command(plan,Path('/unused'),None)
    assert 'forced_login_method="chatgpt"' in command
    assert 'features.multi_agent=false' in command
    assert 'sandbox_workspace_write.exclude_slash_tmp=true' in command
    assert 'sandbox_workspace_write.exclude_tmpdir_env_var=true' in command
    assert command[command.index('--add-dir')+1].endswith('/transport')
    assert '--sandbox' in command and '--ignore-user-config' in command
    assert 'danger-full-access' not in command
    with pytest.raises(ValueError,match='approve-agent-runs'):
        run_plan(plan,Path('/tmp/must-not-start-pilot-without-approval'))


@pytest.mark.parametrize('task',task_suite('pilot-v1'),ids=lambda t:t.id)
def test_new_task_public_and_independent_checks_fail_then_pass(task,tmp_path):
    repo=tmp_path/'repo'
    seed_repository(task,repo)
    env=dict(os.environ,PYTHONPATH=str(SOURCE),PYTHONDONTWRITEBYTECODE='1',
             PYTEST_DISABLE_PLUGIN_AUTOLOAD='1',PROMPTSIEVE_BENCH_PYTHON=sys.executable)
    before=verify(task,repo,tmp_path,env,20)
    assert not before['passed']
    public_bad=subprocess.run([sys.executable,'workload.py'],cwd=repo,env=env,capture_output=True,timeout=30)
    assert public_bad.returncode!=0
    assert task.preservation_markers()[0] in public_bad.stdout.decode()
    if task.expected_unchanged:
        assert len(public_bad.stdout+public_bad.stderr)<6000
    else:
        assert len(public_bad.stdout+public_bad.stderr)>6000
    (repo/'subject.py').write_text(task.solution)
    assert verify(task,repo,tmp_path,env,20)['passed']
    public_good=subprocess.run([sys.executable,'workload.py'],cwd=repo,env=env,capture_output=True,timeout=30)
    assert public_good.returncode==0,public_good.stdout.decode()


@pytest.mark.skipif(os.name=='nt',reason='POSIX pilot tools')
def test_pilot_relative_wrapper_survives_login_shell_and_disabled_baseline(tmp_path):
    task=task_suite('pilot-v1')[0]
    traces=[]
    for arm in ('baseline','optimized'):
        private=tmp_path/arm
        private.mkdir()
        repo=private/'repo'
        seed_repository(task,repo)
        env=dict(os.environ,PYTHONPATH=str(SOURCE),PROMPTSIEVE_BENCH_COUNTER='heuristic',
                 PYTEST_DISABLE_PLUGIN_AUTOLOAD='1')
        setup_transport(repo,private,'codex-wrapper',arm,env)
        output=subprocess.run(['bash','-lc','./tools/prompt-sieve run -- ./tools/python workload.py'],
            cwd=repo,env=env,capture_output=True,timeout=30)
        assert output.returncode==1
        row=json.loads(Path(env['PROMPTSIEVE_BENCH_TRACE']).read_text())
        traces.append(row)
        assert row['eligible']
        assert ('[PromptSieve shortened this output;' in output.stdout.decode())==(arm=='optimized')
    assert not traces[0]['changed'] and traces[1]['changed']


def test_pilot_dry_run_never_constructs_a_live_command(tmp_path,monkeypatch):
    def prohibited(*a,**k):
        pytest.fail('a remote command was constructed during fixture dry run')
    monkeypatch.setattr('promptsieve.benchmark.harness.agent_command',prohibited)
    monkeypatch.setattr('promptsieve.benchmark.harness.isolate_pilot_auth',prohibited)
    plan=make_plan(suite='pilot-v1',integrations=['codex-wrapper'],task_ids=['pilot-shell-quoting'])
    result=run_plan(plan,tmp_path/'result',progress=lambda _:None,
                   evidence_dir=tmp_path/'benchmark-results'/'evidence')
    assert all(r['success'] and r['usage'] is None for r in result['records'])
    assert len(list((tmp_path/'benchmark-results/evidence').glob('*/subject.py')))==2
    assert not list((tmp_path/'benchmark-results/evidence').rglob('auth.json'))


def test_pilot_stops_on_missing_usage_or_unverified_compression():
    records=[dict(arm=arm,usage=dict(reported=True,input_tokens=10,output_tokens=2),
                  trace=[dict(changed=arm=='optimized',evidence='model_visible_transcript')])
             for arm in ('baseline','optimized')]
    assert pilot_stop_reason(records,False) is None
    records[1]['trace'][0]['evidence']='hook_response_emitted'
    assert 'compression unverified' in pilot_stop_reason(records,False)
    assert pilot_stop_reason(records,True) is None  # no compression required for short control
    records[0]['usage']['input_tokens']=None
    assert 'usage unavailable' in pilot_stop_reason(records,True)


def test_launcher_refuses_launch_before_explicit_acknowledgement(tmp_path,monkeypatch):
    from promptsieve.benchmark.pilot import main
    plan=make_plan(mode='agent',suite='pilot-v1',integrations=['codex-wrapper'],model='gpt-6.1-terra')
    path=tmp_path/'plan.json'
    path.write_text(json.dumps(plan))
    monkeypatch.setattr('promptsieve.benchmark.pilot.run_plan',lambda *a,**k:pytest.fail('unauthorized launch'))
    with pytest.raises(SystemExit) as error:
        main(['launch','--plan',str(path),'--approve-plan-sha','incorrect',
              '--output',str(tmp_path/'out'),'--evidence-dir',str(tmp_path/'private')])
    assert error.value.code==2
    with pytest.raises(SystemExit) as error:
        main(['launch','--plan',str(path),'--approve-plan-sha',plan['plan_sha256'],
              '--output',str(tmp_path/'out'),'--evidence-dir',str(tmp_path/'private')])
    assert error.value.code==2


def test_passing_private_cases_cannot_hide_a_public_regression(tmp_path):
    task=task_suite('pilot-v1')[-1]
    repo=tmp_path/'repo'
    seed_repository(task,repo)
    (repo/'subject.py').write_text("import shlex\ndef quote_argv(argv): return 'broken' if argv==['python'] else shlex.join(argv)\n")
    env=dict(os.environ,PYTEST_DISABLE_PLUGIN_AUTOLOAD='1')
    result=verify(task,repo,tmp_path,env,30)
    assert result['private_passed'] and result['public_passed'] is False
    assert not result['passed']
