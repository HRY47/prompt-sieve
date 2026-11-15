"""Phase3 offline validation. Simulated CLI events are never provider evidence."""
import copy
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from promptsieve.benchmark import harness as h
from promptsieve.benchmark import phase3 as p
from promptsieve.benchmark.phase3_report import aggregate, paired, summarize

pytestmark=pytest.mark.skipif(os.name!="posix",reason="phase3 requires POSIX/WSL")


def test_corpus_provenance_and_counterbalanced_schedule():
    tasks=p.tasks()
    assert len(tasks)==6 and sum(t.origin=="new-holdout" for t in tasks)==2
    assert {t.id for t in tasks if t.origin=="unrun-pilot-v1"} == {
        'pilot-dag-scheduler','pilot-stream-lines','pilot-sqlite-batch','pilot-shell-quoting'}
    plan=p.make_plan()
    p.validate(plan)
    assert len(plan['schedule'])==12 and plan['approval_scope']['max_sessions']==24
    for task in tasks:
        order=[s['arms'] for s in plan['schedule'] if s['task']==task.id]
        assert order[0]==order[1][::-1]
        prompts=plan['rendered_prompts'][task.id]
        assert prompts['baseline']==prompts['optimized']
        assert task.files()['tools/bench-tool']==p.tasks()[0].files()['tools/bench-tool']
    for repeat in (0,1):
        trial=[s for s in plan['schedule'] if s['repeat']==repeat]
        assert sum(s['arms'][0]=='baseline' for s in trial)==3
    assert plan['retries']==0 and plan['timeout']==180


@pytest.mark.parametrize('task',p.tasks(),ids=lambda t:t.id)
def test_public_private_checks_fail_before_and_pass_after_reference_repair(task,tmp_path):
    private=tmp_path/'private'
    private.mkdir()
    repo=private/'repo'
    h.seed_repository(task,repo)
    env=p.prepare_environment(repo,private,'baseline','heuristic')
    assert not h.verify(task,repo,private,env,30)['passed']
    (repo/'subject.py').write_text(task.solution)
    check=h.verify(task,repo,private,env,30)
    assert check['passed'] and check['private_passed'] and check['public_passed']


@pytest.fixture(scope='module')
def replay(tmp_path_factory):
    root=tmp_path_factory.mktemp('phase3-replay')
    results={}
    for task in (p.tasks()[0],next(t for t in p.tasks() if t.expected_unchanged)):
        for arm in ('baseline','optimized'):
            private=root/(task.id+'-'+arm)
            private.mkdir()
            repo=private/'repo'
            h.seed_repository(task,repo)
            env=p.prepare_environment(repo,private,arm,'heuristic')
            r=p.record_attempt(p.make_plan(),task,repo,private,arm,'offline',env)
            outputs=[((private/'evidence'/name).read_text(),'./tools/bench-tool -- ./tools/python workload.py',None)
                     for name in ('initial.log','repaired.log')]
            originals={p.sha(f.read_bytes()):f.read_bytes() for f in (private/'evidence').glob('original-*.log')}
            results[task.id,arm]=(task,r,outputs,originals)
    return results


def test_routing_recovery_and_pass_through_control(replay):
    for (task_id,arm),(task,record,outputs,originals) in replay.items():
        assert record['success'] and record['usage'] is None and record['total_tokens'] is None
        assert p.audit(task,record['trace'],outputs,arm,originals)['passed']
        if task.expected_unchanged:
            assert record['activation']['eligible_outputs']==0
            assert not any(t['changed'] for t in record['trace'])
        elif arm=='optimized':
            assert record['activation']['verified_compressed_outputs']==2
            assert len(originals)==2


def test_negative_activation_cases_are_not_silent_successes(replay):
    task,r,outputs,originals=replay['pilot-dag-scheduler','optimized']
    assert not p.audit(task,[],outputs,'optimized',originals)['passed']
    assert not p.audit(task,r['trace'],[],'optimized',originals)['passed']
    assert not p.audit(task,r['trace'],outputs,'optimized',{})['passed']
    rows=copy.deepcopy(r['trace']); rows[0]['disposition']='storage_fallback'
    assert 'fallback_or_execution_error' in p.audit(task,rows,outputs,'optimized',originals)['failures']
    # A real eligible diagnostic bypass is checked even when routed outputs match.
    raw=next(iter(originals.values())).decode()
    result=p.audit(task,r['trace'],outputs+[(raw,'python workload.py',None)],'optimized',originals)
    assert 'eligible_output_bypassed_delivery' in result['failures']
    # Exact source reads do not become eligible just because they are long.
    result=p.audit(task,r['trace'],outputs+[(raw,'cat source.py',None)],'optimized',originals)
    assert result['passed']


def test_control_does_not_mask_missing_or_changed_output(replay):
    task,r,outputs,originals=replay['pilot-shell-quoting','optimized']
    assert not p.audit(task,r['trace'],[], 'optimized',originals)['passed']
    changed=copy.deepcopy(r['trace'])
    changed[0]['original_bytes_sha256']='different'
    changed[0]['changed']=True
    assert not p.audit(task,changed,outputs,'optimized',originals)['passed']


def test_no_live_command_or_auth_read_without_new_approval(tmp_path,monkeypatch):
    def forbidden(*args,**kwargs):
        pytest.fail('approval gate must precede processes/authentication')
    monkeypatch.setattr(subprocess,'Popen',forbidden)
    monkeypatch.setattr(h,'isolate_pilot_auth',forbidden)
    with pytest.raises(ValueError,match='new explicit'):
        p.run(p.make_plan(),tmp_path/'benchmark-results/no-live',mode='agent')
    assert not (tmp_path/'benchmark-results/no-live').exists()


def test_plan_scope_and_preservation_are_bound(tmp_path):
    plan=p.make_plan()
    bad=copy.deepcopy(plan);bad['repeats']=3;bad.pop('plan_sha256');bad['plan_sha256']=p.fingerprint(bad)
    with pytest.raises(ValueError,match='changed'):
        p.validate(bad)
    with pytest.raises(ValueError,match='preservation manifest'):
        p.run(plan,tmp_path/'benchmark-results/no-output',preservation={})


def test_task_failures_continue_but_safety_usage_activation_failures_stop():
    record=dict(check={'immutable_files_ok':True},usage=dict(reported=True,input_tokens=100,output_tokens=10,cached_input_tokens=50),
        activation={'passed':True},exit_code=0,timed_out=False,error=None,success=False,task_check_success=False)
    assert p.stop_reason(record) is None
    record['usage']['cached_input_tokens']=None
    assert 'usage unavailable' in p.stop_reason(record)
    record['usage']['cached_input_tokens']=50
    record['activation']={'passed':False,'failures':['missing transcript']}
    assert 'activation failed' in p.stop_reason(record)


def synthetic_result():
    result=dict(protocol='phase3-v1',mode='agent',live_sessions_started=4,
        plan_sha256='synthetic-test-only',stop_reason=None,records=[],schedule=[])
    for task in ('a','b'):
        result['schedule'].append(dict(task=task,repeat=0,arms=['baseline','optimized']))
        for arm in ('baseline','optimized'):
            result['records'].append(dict(task=task,origin='synthetic-unit-test',repeat=0,arm=arm,
                success=not (task=='b' and arm=='optimized'),task_check_success=not(task=='b' and arm=='optimized'),
                usage=dict(reported=True,input_tokens=100 if arm=='baseline' else 50,cached_input_tokens=20,output_tokens=10,reasoning_tokens=None,cache_write_tokens=0),
                total_tokens=110 if arm=='baseline' else 60,metrics={'wall_seconds':2},compressor_seconds=.01,
                wrapper_overhead_seconds=.02,activation=dict(passed=True,eligible_outputs=2,verified_compressed_outputs=2),
                local_original_tokens=1000,local_delivered_tokens=100))
    return result


def test_aggregate_retains_failures_and_never_substitutes_local_counts():
    result=synthetic_result()
    summary=summarize(result)['aggregate']
    assert summary['regressions']==1 and summary['successful_optimizations']==1
    assert summary['baseline']['provider_total_input_plus_output']==220
    assert summary['optimized']['provider_total_input_plus_output']==120
    assert summary['both_successful_pairs']==1
    assert summary['task_cluster_bootstrap_95ci']['provider_total_savings'] is not None
    result['records'][-1]['usage']=None;result['records'][-1]['total_tokens']=None
    summary=summarize(result)['aggregate']
    assert summary['all_scheduled_provider_total_savings_fraction'] is None
    assert summary['optimized']['provider_reported_usage']['input_tokens'] is None
    assert summary['task_cluster_bootstrap_95ci']['provider_total_savings'] is None
    # Partial pair must remain in planned denominators and in per-pair output.
    result['records'].pop()
    summary=summarize(result)['aggregate']
    assert summary['missing_or_unstarted_pairs']==1 and summary['optimized']['unstarted_sessions']==1
    assert len(paired(result))==2


def test_cluster_bootstrap_is_seeded_and_keeps_repeated_tasks_together():
    result=synthetic_result()
    for p0 in list(result['schedule']):
        result['schedule'].append(dict(p0,repeat=1,arms=p0['arms'][::-1]))
    for r in list(result['records']):
        result['records'].append(dict(r,repeat=1))
    a=summarize(result)['aggregate']['task_cluster_bootstrap_95ci']
    b=summarize(result)['aggregate']['task_cluster_bootstrap_95ci']
    assert a==b and a['provider_total_savings'] is not None


def test_guard_handles_simulated_cli_error_without_running_codex(tmp_path,monkeypatch):
    from promptsieve.benchmark.phase3_exec import Guard
    original=subprocess.Popen
    def fake_process(argv,**kwargs):
        # Execute only local Python; the real codex binary is never invoked.
        return original([sys.executable,'-c',"import json;print(json.dumps({'type':'error','message':'model unavailable'}))"],**kwargs)
    monkeypatch.setattr(subprocess,'Popen',fake_process)
    plan=p.make_plan()
    guard=Guard(plan,tmp_path)
    arm=guard.slots[0]['arm']
    argv=h.agent_command(dict(suite='activation-v2',model=plan['model'],reasoning_effort='medium',integrations=['codex-wrapper']),tmp_path/'repo',None)
    env=dict(os.environ,PROMPTSIEVE_BENCH_PROTOCOL='activation-v2',PROMPTSIEVE_BENCH_ARM=arm)
    for key in ('OPENAI_API_KEY','CODEX_API_KEY','OPENAI_BASE_URL','OPENAI_API_BASE'):
        env.pop(key,None)
    guard.execute(argv,tmp_path,env,180)
    assert guard.reason and len(guard.started)==1
    with pytest.raises(RuntimeError,match='no further'):
        guard.execute(argv,tmp_path,env,180)
    assert len(json.loads((tmp_path/'execution-ledger.json').read_text())['attempts'])==1
