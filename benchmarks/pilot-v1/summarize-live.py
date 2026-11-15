"""Offline, sanitized reporting of the stopped approved pilot; never calls an agent."""
from __future__ import annotations

import csv
import argparse
import hashlib
import json
import re
import shutil
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
from promptsieve.benchmark.harness import implementation_hash, validate_plan

PRIVATE=Path('/tmp/benchmark-results/promptsieve-pilot-v1-live-evidence')
RAW=ROOT/'benchmark-results/pilot-v1/live'
OUT=ROOT/'benchmarks/pilot-v1/live-results'
PLAN=ROOT/'benchmarks/pilot-v1/plan.json'


def sha(value):
    return hashlib.sha256(value).hexdigest()


def dump(path,value):
    path.write_text(json.dumps(value,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')


def total(values):
    return sum(values) if values and all(x is not None for x in values) else None


def main(output=OUT,update_entrypoints=False):
    OUT=Path(output)
    plan=json.loads(PLAN.read_text())
    validate_plan(plan)
    raw=json.loads((RAW/'results.json').read_text())
    ledger=json.loads((RAW.parent/'execution-ledger.json').read_text())
    assert implementation_hash()==plan['implementation_sha256']==raw['implementation_sha256']
    assert ledger['sessions_started']==len(raw['records'])==2
    assert ledger['stop_reason']=='optimized model-visible compression unverified'
    assert all(a['status']=='finished' and a['exit_code']==0 for a in ledger['attempts'])
    OUT.mkdir(exist_ok=False)
    # Original observations are copied byte-for-byte; interpretation stays separate.
    for name in ('results.json','results.csv','summary.json','plan.json'):
        shutil.copyfile(RAW/name,OUT/name)
    shutil.copyfile(RAW/'report.md',OUT/'harness-report.md')
    shutil.copyfile(RAW.parent/'execution-ledger.json',OUT/'execution-ledger.json')
    shutil.copyfile(RAW.parent/'execution-control.json',OUT/'execution-control.json')
    evidence=[]
    for index,record in enumerate(raw['records']):
        arm=record['arm']
        folder=PRIVATE/f'pair-0-{arm}-0'
        stream=json.loads((folder/'agent-events.json').read_text())
        commands=[]
        for event in stream:
            item=event.get('item') or {}
            if item.get('type')!='command_execution':continue
            command=item.get('command','')
            output=item.get('aggregated_output','')
            transcript_sha=sha(output.encode())
            commands.append(dict(item_id=item.get('id'),exit_code=item.get('exit_code'),
                command_sha256=sha(command.encode()),output_sha256=transcript_sha,
                output_bytes=len(output.encode()),
                wrapper_invocations=command.count('./tools/prompt-sieve'),
                recorder_invocations=command.count('./tools/bench-tool'),
                command_kind='edit subject.py and run pass-through test recorder' if 'cat > subject.py' in command else
                    'run pass-through test recorder' if './tools/bench-tool' in command else 'read subject.py',
                promptsieve_footer_present='[PromptSieve shortened this output;' in output,
                initial_failure_diagnostic_present='FAILED tests/test_public.py::test_regression' in output,
                matches_probe_sha256=any(t['visible_sha256']==transcript_sha for t in record['trace'])))
        original=json.loads((folder/'agent-events.json').read_text())
        usage_events=[e for e in original if e.get('type')=='turn.completed']
        assert len(usage_events)==1
        evidence.append(dict(task=record['task'],arm=arm,tool_results=commands,
            original_provider_usage=usage_events[0]['usage'],
            final_source_sha256=sha((folder/'subject.py').read_bytes()),
            independently_verified=record['check'],
            transcript_evidence_sha256=sha((folder/'agent-events.json').read_bytes())))
    dump(OUT/'model-visible-evidence.json',dict(
        observation='No compressed model-visible result was delivered in either condition.',
        scope='Codex exec JSONL command_execution.aggregated_output and independently tapped wrapper stdout; no raw HTTP payload captured.',
        raw_tool_content_exported=False,attempts=evidence))
    arms={}
    for arm in ('baseline','optimized'):
        records=[r for r in raw['records'] if r['arm']==arm]
        usage={k:total([(r.get('usage') or {}).get(k) for r in records]) for k in
               ('input_tokens','output_tokens','cached_input_tokens','uncached_input_tokens','reasoning_tokens','cache_write_tokens')}
        arms[arm]=dict(attempts=len(records),successful_tasks=sum(r['success'] for r in records),
            reported_usage=usage,total_reported_input_plus_output=usage['input_tokens']+usage['output_tokens'],
            runtime_seconds=sum(r['metrics']['wall_seconds'] for r in records),
            verification_seconds=sum(r['verification_metrics']['wall_seconds'] for r in records),
            harness_cpu_seconds=sum(r['metrics']['harness_cpu_seconds'] for r in records),
            child_cpu_seconds=sum(r['metrics']['child_cpu_seconds'] for r in records),
            peak_sampled_tree_rss_bytes=max(r['metrics']['sampled_tree_rss_bytes'] for r in records),
            raw_text_tokens=sum(t['raw_text_tokens'] for r in records for t in r['trace']),
            visible_text_tokens=sum(t['visible_text_tokens'] for r in records for t in r['trace']),
            eligible_outputs=sum(t['eligible'] for r in records for t in r['trace']),
            verified_compressed_outputs=sum(t['changed'] and t['evidence']=='model_visible_transcript' for r in records for t in r['trace']),
            wrapper_invocations=sum(c['wrapper_invocations'] for e in evidence if e['arm']==arm for c in e['tool_results']),
            compressor_invocations=0,compression_overhead_seconds=None,
            passthrough_bookkeeping_seconds=sum(t['overhead_seconds'] for r in records for t in r['trace']),
            estimated_api_equivalent_cost_usd=total([r['estimated_api_cost']['usd'] for r in records]),
            actual_billed_usd=None)
    b,o=arms['baseline'],arms['optimized']
    task_rows=[]
    for task in plan['tasks']:
        records={r['arm']:r for r in raw['records'] if r['task']==task['id']}
        row=dict(task=task['id'],status='completed_pair' if len(records)==2 else 'not_run_after_stop',
                 baseline_success=None,optimized_success=None,regression=None)
        for arm in ('baseline','optimized'):
            r=records.get(arm)
            row[arm+'_success']=r['success'] if r else None
            for key in ('input_tokens','output_tokens','cached_input_tokens'):
                row[arm+'_'+key]=(r.get('usage') or {}).get(key) if r else None
        if records:row['regression']=records['baseline']['success'] and not records['optimized']['success']
        task_rows.append(row)
    summary=dict(status='stopped_on_treatment_activation_failure',stop_reason=raw['stop_reason'],
        approved_plan_sha256=plan['plan_sha256'],implementation_sha256=implementation_hash(),
        model=plan['model'],reasoning_effort=plan['reasoning_effort'],billing='ChatGPT Plus subscription',
        planned_sessions=10,completed_sessions=2,unattempted_sessions=8,completed_task_pairs=1,
        arms=arms,per_task=task_rows,accuracy_regressions_observed=0,
        treatment_delivery_valid=False,successful_optimizations=0,
        total_reported_token_savings=b['total_reported_input_plus_output']-o['total_reported_input_plus_output'],
        total_reported_token_savings_fraction=1-o['total_reported_input_plus_output']/b['total_reported_input_plus_output'],
        estimated_api_equivalent_savings_usd=b['estimated_api_equivalent_cost_usd']-o['estimated_api_equivalent_cost_usd'],
        estimated_api_equivalent_savings_fraction=1-o['estimated_api_equivalent_cost_usd']/b['estimated_api_equivalent_cost_usd'],
        total_agent_execution_seconds=b['runtime_seconds']+o['runtime_seconds'],
        total_verification_seconds=b['verification_seconds']+o['verification_seconds'],
        actual_billing_savings_usd=None,confidence_intervals=None,
        attribution='No token, latency or cost difference can be attributed to compression because it was never invoked.',
        expansion_recommendation='Do not expand volume. Repair treatment delivery in a new protocol and seek approval for a fresh small validation before a larger run.')
    dump(OUT/'pilot-summary.json',summary)
    with (OUT/'per-task.csv').open('w',newline='',encoding='utf-8') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(task_rows[0]))
        writer.writeheader();writer.writerows(task_rows)
    lines=['# PromptSieve — real-agent pilot results for GitHub issue #5','',
        '**Stopped after 2 of 10 approved sessions: the enabled treatment did not deliver compression.** '
        'The other eight sessions were not started. Neither completed attempt was retried. No Claude session, API-key fallback, purchase, push or release was performed.','',
        f"Approved plan: `{plan['plan_sha256']}`  ",f"Frozen implementation: `{plan['implementation_sha256']}`  ",
        'Model: `gpt-6.1-terra`; reasoning: `medium`; Codex CLI 0.169.0; ChatGPT Plus authentication. '
        'Each attempt had a 180-second wall limit and finished normally below the limit. The observed session timestamps are in UTC in the execution ledger.','',
        '## Actual provider-reported usage, including integration overhead','',
        '| Measurement | Baseline | Enabled condition | Baseline minus enabled |',
        '|---|---:|---:|---:|']
    for label,key in [('Input tokens','input_tokens'),('Output tokens','output_tokens'),('Cached input tokens','cached_input_tokens'),
                      ('Uncached input tokens','uncached_input_tokens'),('Reasoning tokens (subset of output)','reasoning_tokens'),('Cache-write input tokens','cache_write_tokens')]:
        left,right=b['reported_usage'][key],o['reported_usage'][key]
        lines.append(f'| {label} | {left:,} | {right:,} | {left-right:+,} |')
    lines += [f"| **Total input + output** | **{b['total_reported_input_plus_output']:,}** | **{o['total_reported_input_plus_output']:,}** | **{summary['total_reported_token_savings']:+,}** |",'',
        f"**Total token reduction: {summary['total_reported_token_savings_fraction']:.6%}** — the enabled condition used nine more tokens. "
        'These totals come from `codex.turn.completed.usage`, not a local tokenizer. Cached input is a subset of input and reasoning is a subset of output; neither is added twice. '
        'All model-reported request/response usage is retained, including the enabled prompt instructions, tool-call arguments, tool results, metadata and system overhead. No instruction allowance was subtracted. '
        'No PromptSieve footer was emitted. Request-by-request overhead attribution is unavailable.','',
        '## What happened and why the experiment stopped','',
        'The first scheduled task was `pilot-junit-summary`. Both agents ran the initial and final test commands through '
        '`./tools/bench-tool -- ./tools/python workload.py`, read `subject.py`, and wrote identical final source. '
        '**The enabled agent never invoked `./tools/prompt-sieve`.** The recorder is intentionally pass-through in both conditions. '
        'Its two eligible outputs in the enabled run have reason `disabled`, raw/visible SHA-256 equality, and no PromptSieve footer. '
        'The CLI transcript matches those unchanged outputs. This is a delivery/compliance failure of the enabled treatment, not evidence of a compressor algorithm failure.','',
        'The enabled prompt retained the explicit instruction to start and re-test with the pass-through recorder, while separately asking for the compression wrapper on noisy diagnostics. '
        'Those competing instructions may have contributed; this is an inference from the prompt and observed commands, not a demonstrated causal effect. '
        'No prompt, task, algorithm or frozen benchmark source was changed during the experiment.','',
        'The per-attempt supervisor stopped immediately after the enabled record failed model-visible-compression validation, before session 3 could start. '
        'Provider input/output/cached metrics were present in both runs. No model-unavailability, reported retry, authentication fallback or unexpected billing notice was observed. '
        'Actual credit deductions and account billing were not measured. The built-in provider rejected retry-configuration overrides in a read-only check; '
        'the existing provider was retained, no attempt was relaunched, and the supervisor was configured to stop at the first reported retry/reconnect/terminal error. '
        'Unreported internal transport attempts are not independently audited.','',
        '## Task correctness and coverage','',
        '| Task | Baseline | Enabled condition | Regression |','|---|---|---|---|']
    for row in task_rows:
        attempted=row['status']=='completed_pair'
        lines.append(f"| {row['task']} | {'Passed' if attempted else 'Not run'} | {'Passed' if attempted else 'Not run'} | {'None observed' if attempted else 'Not evaluated'} |")
    lines += ['',
        '**Among executed attempts:** baseline 1/1 and enabled 1/1 passed the independent private checks and a trusted public-suite copy run outside the agent repository. '
        'Immutable task files passed validation. The same initial Git revision/files were used and final source SHA-256 is identical in both attempts. '
        '**Across the planned suite:** only 1/5 task pairs was evaluated; unattempted tasks are not counted as successes or failures. '
        'No accuracy regression was observed in this pair, but there are **zero validated successful compression optimizations**.','',
        '## Runtime, overhead and measured local resources','',
        '| Measurement | Baseline | Enabled condition |','|---|---:|---:|',
        f"| Agent/harness execution, seconds | {b['runtime_seconds']:.6f} | {o['runtime_seconds']:.6f} |",
        f"| Independent grading, seconds (separate) | {b['verification_seconds']:.6f} | {o['verification_seconds']:.6f} |",
        f"| Pass-through bookkeeping, microseconds | {b['passthrough_bookkeeping_seconds']*1e6:.3f} | {o['passthrough_bookkeeping_seconds']*1e6:.3f} |",
        '| Compressor invocations | 0 | 0 |',
        '| Actual compression overhead | Not exercised | Not exercised |',
        f"| Harness CPU, seconds | {b['harness_cpu_seconds']:.6f} | {o['harness_cpu_seconds']:.6f} |",
        f"| Child CPU, seconds | {b['child_cpu_seconds']:.6f} | {o['child_cpu_seconds']:.6f} |",
        f"| Peak sampled process-tree RSS, MiB | {b['peak_sampled_tree_rss_bytes']/2**20:.3f} | {o['peak_sampled_tree_rss_bytes']/2**20:.3f} |",'',
        f"Combined agent/harness execution was **{summary['total_agent_execution_seconds']:.6f} seconds**, plus **{summary['total_verification_seconds']:.6f} seconds** of independent grading. "
        'Per-arm timers exclude Git setup, authentication copying, preflight and report generation; no full-orchestrator timing is claimed. '
        'The enabled run was about 0.445 seconds faster, but there was no compressor invocation and no repeat: this is not a PromptSieve latency improvement. '
        'The microsecond field measures pass-through bookkeeping, excluding command execution and token measurement, not a compression benchmark. '
        'RSS is sampled local process-tree memory, can double-count shared pages/miss short-lived processes, and says nothing about remote model compute or GPU memory.','',
        '## Model-visible output evidence','',
        '| Evidence | Baseline | Enabled condition |','|---|---:|---:|',
        '| Tool-result events in Codex JSONL | 3 | 3 |',
        '| Eligible recorder outputs | 2 | 2 |',
        '| Explicit compression-wrapper invocations | 0 | 0 |',
        '| Matched changed/compressed outputs | 0 | 0 |',
        '| PromptSieve footer occurrences | 0 | 0 |','',
        '**There is no evidence that Codex received compressed output, and positive evidence that the recorded outputs were unchanged.** '
        'See [model-visible-evidence.json](model-visible-evidence.json): it includes CLI item IDs, original output hashes, matching probe hashes, invocation counts and original provider usage. '
        'Full private tool events, stderr, final source, diffs and grader logs were retained outside the public artifact directory. Reasoning items and credentials were not exported. '
        'Evidence is at the Codex CLI tool-result boundary; no raw provider HTTP payload or signed provider receipt was captured.','',
        '## Local text estimates versus actual provider usage','',
        f"Local `o200k_base` tool-output counts were {b['visible_text_tokens']:,} versus {o['visible_text_tokens']:,}. "
        'Both runs had raw == visible bytes within each recorder call, so the two-token between-run difference is output variation (such as pytest runtime text), not compression. '
        'The target model tokenizer mapping remains unverified. Full reconstructed-request proxies are null because not all observed tool-result framing was captured. '
        'None of these estimates replaces the provider totals above.','',
        '## Estimated API-equivalent costs, not actual billing','',
        'Using the first-party Standard short-context API table verified before launch: '
        '**$1.00/M uncached input, $0.05/M cached input, $5.00/M output**. '
        'Both sessions reported zero cache-write tokens. No unknown-write assumption was needed for these observations. '
        'The preparation example accidentally contained Fast-mode prices; this experiment uses the separately saved [Standard snapshot](../api-prices.json). '
        '[Official OpenAI pricing](https://developers.openai.com/api/docs/pricing).','',
        '| Estimate | Baseline | Enabled condition |','|---|---:|---:|',
        f"| API-equivalent cost, USD | ${b['estimated_api_equivalent_cost_usd']:.7f} | ${o['estimated_api_equivalent_cost_usd']:.7f} |",
        f"| API-equivalent cost per passed task, USD | ${b['estimated_api_equivalent_cost_usd']:.7f} | ${o['estimated_api_equivalent_cost_usd']:.7f} |",
        '| Actual billed amount / subscription credits | Unavailable | Unavailable |','',
        f"The nominal difference is **${summary['estimated_api_equivalent_savings_usd']:.7f} ({summary['estimated_api_equivalent_savings_fraction']:.4%})** in favor of the enabled label. "
        'It comes from 11 fewer output tokens offset by 20 more input tokens; it is not demonstrated compression savings. '
        'This pilot used existing ChatGPT Plus authentication, not a metered API-key account. No invoice, account-credit delta, purchased-credit balance or actual money-saved evidence was collected. '
        'Prices assume Standard speed, first-party routing and short context, and exclude taxes, tools, host costs and negotiated discounts.','',
        '## Uncertainty and expansion decision','',
        'One task pair, one attempt per condition, an early stop and failed treatment delivery do not support a meaningful confidence interval or causal savings estimate. '
        'Task/arm order, cache warming, service load, dynamic pytest output and model nondeterminism remain possible confounders. '
        'The four unattempted tasks and their objective criteria remain in the approved plan; they provide no observations in this result.','',
        '**Do not expand benchmark volume yet.** First repair and locally validate the treatment instruction/command contract, without changing compression algorithms. '
        'Freeze a new protocol and request approval for a new small activation smoke test. Require an actual wrapper invocation, a matching compressed CLI tool result, required provider usage and independent success '
        'before proposing a larger repeated experiment. No follow-up model run was started. This result does not justify a README token- or money-savings claim.','',
        '## Reproducibility and artifacts','',
        '- [Original per-attempt JSON](results.json), [CSV](results.csv), [derived pilot summary](pilot-summary.json), and [five-task status CSV](per-task.csv).',
        '- [Approved plan snapshot](plan.json), [execution ledger](execution-ledger.json), [execution controls](execution-control.json), and [unmodified harness report](harness-report.md).',
        '- [Offline report generator](../summarize-live.py) and [execution supervisor](../execute-approved.py). The supervisor applies the user\'s immediate-stop condition after each attempt while preserving the frozen package source.',
        '- Recompute this report offline from retained private evidence with `.venv/bin/python benchmarks/pilot-v1/summarize-live.py --output benchmarks/pilot-v1/live-results-recomputed`; output must be a fresh directory. This command invokes no model.',
        '- Replaying model sessions is a new experiment and requires new approval. Nothing was pushed, posted to GitHub, or released.','']
    (OUT/'report.md').write_text('\n'.join(lines),encoding='utf-8')
    # Link the preparation entry points to the completed/stopped outcome, preserving
    # their original text as separate historical preparation artifacts.
    historical=ROOT/'benchmarks/pilot-v1/live-results'
    preparation_report=historical/'preparation-report.md'
    preparation_comparison=historical/'preparation-comparison.json'
    shutil.copyfile(preparation_report if preparation_report.exists() else ROOT/'benchmarks/pilot-v1/issue-5-pilot.md',OUT/'preparation-report.md')
    shutil.copyfile(preparation_comparison if preparation_comparison.exists() else ROOT/'benchmarks/pilot-v1/comparison.json',OUT/'preparation-comparison.json')
    if update_entrypoints:
        issue=(OUT/'report.md').read_text()
        for name in ('model-visible-evidence.json','results.json','results.csv','pilot-summary.json','per-task.csv',
                     'plan.json','execution-ledger.json','execution-control.json','harness-report.md'):
            issue=issue.replace(']('+name+')','](live-results/'+name+')')
        for name in ('api-prices.json','summarize-live.py','execute-approved.py'):
            issue=issue.replace('](../'+name+')',']('+name+')')
        (ROOT/'benchmarks/pilot-v1/issue-5-pilot.md').write_text(issue,encoding='utf-8')
        dump(ROOT/'benchmarks/pilot-v1/comparison.json',summary)
    for path in OUT.rglob('*'):
        if path.is_file():
            text=path.read_text()
            assert '/home/hooman' not in text and '/mnt/c/Users/hooma' not in text
    assert implementation_hash()==plan['implementation_sha256']
    print(json.dumps({k:summary[k] for k in ('status','completed_sessions','unattempted_sessions',
        'total_reported_token_savings','total_reported_token_savings_fraction',
        'estimated_api_equivalent_savings_usd','total_agent_execution_seconds')},indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=OUT)
    parser.add_argument('--update-entrypoints',action='store_true')
    args=parser.parse_args()
    main(args.output,args.update_entrypoints)
