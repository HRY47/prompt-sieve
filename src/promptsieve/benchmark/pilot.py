"""Prepare a five-task pilot without a model; launch only after explicit approval."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

from .corpus import fingerprint, task_suite
from .harness import (SOURCE, git, make_plan, prompt_for, run_plan, seed_repository,
                      validate_plan, verify)
from .report import write_reports


MODEL="gpt-6.1-terra"
DESCRIPTIONS={
    "pilot-dag-scheduler":"Deterministic dependency order; missing nodes, duplicate edges, cycles; independent permutation oracle.",
    "pilot-stream-lines":"UTF-8 and CRLF across every chunk boundary; empty/trailing lines and invalid bytes.",
    "pilot-sqlite-batch":"Rollback on partial failure; missing products, duplicate updates, and outer-transaction preservation.",
    "pilot-junit-summary":"Nested/namespaced XML, status precedence, fractional duration, and invalid duration rejection.",
    "pilot-shell-quoting":"POSIX quoting roundtrips over seeded adversarial argument strings; short-output pass-through control.",
}


def dump(path,value):
    with Path(path).open('x',encoding='utf-8') as stream:
        stream.write(json.dumps(value,indent=2,ensure_ascii=False)+'\n')


def prepare_repositories(plan,workspace_root):
    """Keep reviewable pristine paired clones outside tracked benchmark data."""
    workspace_root=Path(workspace_root).resolve()
    if 'benchmark-results' not in workspace_root.parts:
        raise ValueError('prepared workspaces must live under ignored benchmark-results/')
    workspace_root.mkdir(parents=True,exist_ok=False)
    workspace_root.chmod(0o700)
    rows=[]
    for task in task_suite('pilot-v1'):
        root=workspace_root/task.id
        root.mkdir(mode=0o700)
        seed=seed_repository(task,root/'seed')
        initial=[]
        for arm in ('baseline','optimized'):
            private=root/arm
            private.mkdir(mode=0o700)
            repo=private/'repo'
            git(['clone','-q','--no-hardlinks',str(root/'seed'),str(repo)],root)
            env=dict(os.environ,PYTHONPATH=str(SOURCE),PYTEST_DISABLE_PLUGIN_AUTOLOAD='1',
                     PYTHONDONTWRITEBYTECODE='1',PROMPTSIEVE_BENCH_PYTHON=sys.executable)
            check=verify(task,repo,private,env,30)
            assert not check['passed'], 'an unrepaired pilot task must fail its independent criteria'
            revision=git(['rev-parse','HEAD'],repo)
            status=git(['status','--porcelain','--untracked-files=all'],repo)
            assert not status, 'prepared task repositories must remain pristine'
            initial.append(revision)
            (private/'prompt.txt').write_text(prompt_for(task,'codex-wrapper',arm),encoding='utf-8')
        assert initial==[seed,seed]
        rows.append(dict(task=task.id,initial_revision=seed,baseline_revision=initial[0],
            optimized_revision=initial[1],initial_files_sha256=fingerprint(task.files()),
            identical_initial_state=True,baseline_precondition_failed=True,optimized_precondition_failed=True,
            independent_criteria=DESCRIPTIONS[task.id]))
    return rows


def write_issue_report(output,plan,dry,prepared,readiness,live=None):
    actual=(live or {}).get('records',[])
    latest={(r['task'],r['arm']):r for r in actual}
    rows=[]
    for task in task_suite('pilot-v1'):
        rows.append(dict(task=task.id,criteria=DESCRIPTIONS[task.id],
            actual_baseline=latest.get((task.id,'baseline')),
            actual_optimized=latest.get((task.id,'optimized'))))
    comparison=dict(status='awaiting_explicit_approval' if live is None else 'live_pilot_recorded',
        model=MODEL,planned_sessions=10,actual_sessions=len(actual),
        authentication='existing ChatGPT Plus subscription; API-key fallback prohibited',
        maximum_possible_usd=None,subscription_or_existing_credit_usage='not measured before launch',
        actual_money_saved=None,plan_sha256=plan['plan_sha256'],readiness=readiness,per_task=rows,
        stop_reason=(live or {}).get('stop_reason'))
    target=Path(output)
    dump(target/'comparison.json',comparison)
    lines=['# GitHub issue #5 — real-agent pilot preparation','',
        '**Awaiting approval. No live coding-agent sessions have been launched.**' if live is None else '**Live pilot results; retain all failed and unattempted tasks.**','',
        f"Plan SHA-256: `{plan['plan_sha256']}`  ",f"Corpus SHA-256: `{plan['corpus_sha256']}`  ",
        f"Implementation SHA-256: `{plan['implementation_sha256']}`",'',
        '## Environment and activation','',
        '| Environment | Installed/authenticated | PromptSieve state |',
        '|---|---|---|',
        f"| WSL Codex | {readiness['codex']['version']}; {readiness['codex']['authentication']} / {readiness['codex']['subscription']} reported locally | Source-backed project wrapper is tested locally; model-visible activation awaits a live transcript. User/global skill absent. |",
        f"| Windows Claude Code | {readiness['claude_windows']['version']}; {readiness['claude_windows']['authentication']} / {readiness['claude_windows']['subscription']} reported by native CLI | No installed PromptSieve plugin reported. Current POSIX harness cannot launch this native executable directly. Deferred; zero Claude sessions requested. |",
        '| Free local agent model | Ollama/LM Studio executable and standard model stores not found in checked locations | No local coding-agent model endpoint was verified. |','',
        'The checkout reports PromptSieve 0.2.0 but existing distribution metadata reports 0.1.1; the pilot explicitly uses the fingerprinted checkout through project-local launchers. It does not assume the global package is current. '
        'Windows status/plugin checks were read-only and needed WSL interop outside the command sandbox. No model prompt was supplied. Credentials, emails and account IDs were excluded from this report.','',
        'The local Codex filesystem sandbox probe passed outside the enclosing command sandbox: baseline output stayed unchanged, enabled output compressed, telemetry was writable, and grader/authentication sentinels could not be modified. '
        'The nested-sandbox attempt failed before executing a workload; that negative result is retained in `sandbox-nested.json`, with the successful host result in `sandbox-host.json`. '
        'Launch must use the standalone WSL host (or an explicitly approved host command), retaining the inner workspace sandbox. The launcher repeats a model-free sandbox check before any model call.','',
        '## Exact requested execution','',
        '- Agent: Codex CLI 0.169.0; explicit model `gpt-6.1-terra`, reasoning `medium`, default/standard speed. The local cached model catalog lists this model and effort; remote availability is not proven without a session.',
        '- Five new tasks × baseline/enabled × one attempt = **10 sessions maximum**. Zero harness retries, no automatic replacement model, no delegated agents, no web search, no continuation/resume.',
        '- Each session has a 180-second wall limit: at most 30 minutes of agent execution, plus local setup and verification. This is a time limit, not a token or dollar cap.',
        '- Existing ChatGPT subscription credentials only (`forced_login_method="chatgpt"`). No API key fallback or credit purchase/top-up is authorized. Credentials are bound into an owner-only temporary CLI configuration after approval, outside the task repositories and evidence; they are never exported.',
        '- New Git clones with identical revisions/files per pair. The ten pristine preview clones are under ignored `benchmark-results/pilot-v1/prepared/`. Launch reconstructs fresh clones from the same frozen task definitions. Relative `./tools/` commands survive a login-shell PATH reset. Only the transport directory is additionally writable; broad temporary-directory write access is disabled.',
        '- Stop after a pair if actual provider input/output usage is missing, or if a long-output optimized task has no verified model-visible compression. Task failures/regressions remain recorded and never count as successful savings.','',
        '## Cost and subscription limits','',
        '**Maximum possible dollar/credit cost is not determinable from the inspected CLI/account metadata.** Codex exposes no hard USD cap in `exec --help`; remaining subscription allowance and purchased-credit balance were not retrieved. '
        'Subscription runs can consume usage limits and may draw existing credits. This approval must explicitly acknowledge that uncertainty; the pilot is not described as free. '
        'No remote run is authorized by preparing this plan. If a strict monetary ceiling is required, keep launch blocked until billing-side controls or a verified free local endpoint exist. '
        '[OpenAI authentication](https://developers.openai.com/codex/auth) distinguishes subscription and API login; '
        '[Codex pricing and limits](https://developers.openai.com/codex/pricing) explains allowance and existing-credit usage. '
        'API-equivalent prices, if calculable from reported usage, are estimates and cannot establish subscription money saved.','',
        '## Five fresh tasks and independent criteria','',
        '| Task | Success criterion |','|---|---|']
    lines += [f"| {row['task']} | {row['criteria']} |" for row in rows]
    lines += ['',
        'The suite is disjoint from all 24 prior benchmark IDs. Four tasks execute 120 meaningful parameterized pytest cases plus a regression; no generated passing log lines are substituted for test execution. '
        'The shell-quoting task is a deliberately short pass-through control. All original sources must fail independent checks and all reference repairs must pass both public and independent checks. '
        'References and private criteria stay outside each agent repository. Task definitions and source hashes are frozen before any live run.','',
        '## Offline dry run','',
        f"Completed {len(dry['records'])} deterministic wrapper attempts; {sum(r['success'] for r in dry['records'])} oracle checks passed. These are local contract/scoring checks, not agent task success. "
        'Every preview baseline/optimized pair has identical initial Git revision and fails its unrepaired success criteria. '
        'Hook enabled/disabled and Codex skill installation/transport are separately checked locally; actual native-Claude host acceptance remains unverified.','',
        '| Task | Dry baseline text tokens | Dry enabled text tokens | Independent oracle checks B / O |',
        '|---|---:|---:|---|']
    for task in task_suite('pilot-v1'):
        arms={r['arm']:r for r in dry['records'] if r['task']==task.id}
        total=lambda arm:sum(t['visible_text_tokens'] for t in arms[arm]['trace'])
        lines.append(f"| {task.id} | {total('baseline')} | {total('optimized')} | {arms['baseline']['success']} / {arms['optimized']['success']} |")
    lines += ['', 'These are local `o200k_base` encoding counts (or the declared dry-run counter), not actual tokens billed by the selected target model. '
        'PromptSieve instructions, wrapper metadata, and output footers are included in separate request proxies. Unknown target-tokenizer mapping and repeated agent context remain limitations.','',
        '## Actual usage and effectiveness','',
        '| Task | Baseline reported input / output / cached | Enabled reported input / output / cached | Actual success B / O |',
        '|---|---|---|---|']
    def usage(r):
        if r is None:return 'not run'
        value=r.get('usage') or {}
        return ' / '.join(str(value.get(k)) if value.get(k) is not None else 'unavailable' for k in ('input_tokens','output_tokens','cached_input_tokens'))
    for row in rows:
        b,o=row['actual_baseline'],row['actual_optimized']
        success=lambda r:'not run' if r is None else str(r['success'])
        lines.append(f"| {row['task']} | {usage(b)} | {usage(o)} | {success(b)} / {success(o)} |")
    lines += ['',
        'Actual provider input, output, reasoning and cache usage, runtime, compressor pipeline overhead, success, regressions and visibility evidence will be exported per attempt to JSON/CSV. '
        'Absent usage stays null. CLI-reported usage is never derived from the local tokenizer. Failures, retries internal to the CLI when observable, and early stops remain in results. '
        'Private tool/terminal evidence, final source and independent failure diagnostics stay under ignored `benchmark-results/`; credentials and reasoning items are excluded. '
        'Five unrepeated task pairs give weak uncertainty estimates and cannot establish general real-world effectiveness. No README savings claim is warranted from preparation or this small pilot alone.','',
        'Nothing has been posted to GitHub, pushed, or released. Compression algorithms have not changed.','']
    (target/'issue-5-pilot.md').write_text('\n'.join(lines),encoding='utf-8')


def prepare(output,workspace_root,counter,readiness_path):
    output=Path(output)
    output.mkdir(parents=True,exist_ok=True)
    readiness=json.loads(Path(readiness_path).read_text())
    if not (output/'readiness.json').exists():
        dump(output/'readiness.json',readiness)
    for name in ('sandbox-nested.json','sandbox-host.json'):
        source=Path(readiness_path).parent/name
        if source.is_file() and not (output/name).exists():
            shutil.copyfile(source,output/name)
    plan=make_plan(mode='agent',suite='pilot-v1',integrations=['codex-wrapper'],model=MODEL,
                   counter=counter,repeats=1,retries=0,timeout=180,reasoning_effort='medium',billing='subscription')
    dump(output/'plan.json',plan)
    prepared=prepare_repositories(plan,workspace_root)
    dump(output/'prepared.json',prepared)
    # Entirely local fixture replay: this branch never constructs an agent command.
    dry_plan=make_plan(suite='pilot-v1',integrations=['codex-wrapper'],counter=counter,repeats=1,billing='local')
    dry=run_plan(dry_plan,output/'dry-run',evidence_dir=Path(workspace_root).parent/'dry-evidence')
    write_reports(dry,output/'dry-run')
    write_issue_report(output,plan,dry,prepared,readiness)
    print(f"Prepared {len(prepared)} identical pairs; no live model invoked. Approval plan: {plan['plan_sha256']}")


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest='command',required=True)
    prep=commands.add_parser('prepare')
    prep.add_argument('--output',required=True)
    prep.add_argument('--workspace-root',required=True)
    prep.add_argument('--readiness',required=True)
    prep.add_argument('--counter',default='heuristic')
    launch=commands.add_parser('launch')
    launch.add_argument('--plan',required=True)
    launch.add_argument('--approve-plan-sha',required=True)
    launch.add_argument('--acknowledge-subscription-usage',action='store_true')
    launch.add_argument('--isolated-host-confirmed',action='store_true')
    launch.add_argument('--output',required=True)
    launch.add_argument('--evidence-dir',required=True)
    launch.add_argument('--prices')
    args=parser.parse_args(argv)
    try:
        if args.command=='prepare':
            prepare(args.output,args.workspace_root,args.counter,args.readiness)
        else:
            plan=json.loads(Path(args.plan).read_text())
            validate_plan(plan)
            if args.approve_plan_sha!=plan['plan_sha256'] or not args.acknowledge_subscription_usage:
                raise ValueError('exact plan SHA and explicit subscription/existing-credit acknowledgement required')
            if plan.get('suite')!='pilot-v1' or plan['model']!=MODEL:
                raise ValueError('this launcher only supports the prepared pilot-v1 model/scope')
            prices=json.loads(Path(args.prices).read_text()) if args.prices else None
            live=run_plan(plan,args.output,approve_agent_runs=True,
                isolated_host_confirmed=args.isolated_host_confirmed,prices=prices,evidence_dir=args.evidence_dir)
            write_reports(live,args.output)
            preparation=Path(args.plan).parent
            dry=json.loads((preparation/'dry-run/results.json').read_text())
            prepared=json.loads((preparation/'prepared.json').read_text())
            readiness=json.loads((preparation/'readiness.json').read_text())
            write_issue_report(args.output,plan,dry,prepared,readiness,live=live)
    except (ValueError,OSError,KeyError) as exc:
        parser.exit(2,f'pilot: {exc}\n')


if __name__=='__main__':
    main()
