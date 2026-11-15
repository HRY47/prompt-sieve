"""Audit/export the completed or stopped phase3-v1 campaign, with no agents.

Run from the repository root. Public exports contain counts/hashes and synthetic
task definitions; original diagnostics/events remain in ignored private evidence.
This exporter refuses overwrites and does not change frozen experiment files.
"""
import csv
import hashlib
import json
import shutil
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
# Use the same installed editable package/import context as the approved CLI.
# Adding src to sys.path also exposes different egg-info metadata and would
# incorrectly trip the frozen environment check during offline reporting.
from promptsieve.benchmark.harness import visible_outputs
from promptsieve.benchmark.phase3 import audit,history_check,required_usage,tasks,validate
from promptsieve.benchmark.phase3_report import paired,savings,summarize

APPROVED='346d0f5e5ba627f1757cb536dfa06f5a6ecab9a7a2a3bc5e398db1e4f3669b39'
RUN=ROOT/'benchmark-results/phase3-v1/live'
EXPORT=ROOT/'benchmarks/phase3-v1/live-results'


def sha(value):
    return hashlib.sha256(value).hexdigest()


def write(path,value):
    with path.open('x',encoding='utf-8') as stream:
        stream.write(json.dumps(value,indent=2)+'\n')


def main():
    data=json.loads((RUN/'results.json').read_text())
    plan=json.loads((RUN/'plan.json').read_text())
    ledger=json.loads((RUN/'execution-ledger.json').read_text())
    snapshot=json.loads((RUN.parent/'pre-execution-snapshot.json').read_text())
    assert data['plan_sha256']==plan['plan_sha256']==ledger['approved_plan_sha256']==APPROVED
    validate(plan)
    history_check(snapshot['files'])
    assert len(ledger['attempts'])==data['live_sessions_started']<=24
    assert len(data['records'])<=len(ledger['attempts'])
    assert all('wall_seconds' in a for a in ledger['attempts']), 'a session is still active'
    assert data.get('stop_reason') or len(data['records'])==24, 'campaign not finished/stopped'
    slots=[dict(task=p['task'],repeat=p['repeat'],arm=arm) for p in plan['schedule'] for arm in p['arms']]
    for actual,slot in zip(ledger['attempts'],slots):
        assert all(actual[k]==v for k,v in slot.items())
    for record,slot in zip(data['records'],slots):
        assert all(record[k]==v for k,v in slot.items())
    corpus={t.id:t for t in tasks()}
    verification=[]
    emission=[]
    warnings=[]
    usage_events=[]
    for record in data['records']:
        directory=RUN/'private-evidence'/f"pair-{record['pair_index']}-{record['arm']}"
        stream=json.loads((directory/'agent-events.json').read_text())
        outputs=visible_outputs(stream,'codex')
        originals={sha(p.read_bytes()):p for p in directory.glob('original-*.log')}
        audit_result=audit(corpus[record['task']],record['trace'],outputs,record['arm'],
                           {key:p.read_bytes() for key,p in originals.items()})
        assert audit_result==record['activation'], 'post-run activation audit differs'
        verification.append(dict(task=record['task'],repeat=record['repeat'],arm=record['arm'],
            task_checks=record['check'],activation=audit_result,valid_completion=record['success'],
            final_subject_sha256=sha((directory/'subject.py').read_bytes())))
        terminals=[e for e in stream if e.get('type')=='turn.completed']
        if required_usage(record.get('usage')):
            assert len(terminals)==1
            assert all(terminals[0]['usage'][k]==record['usage'][k]
                for k in ('input_tokens','cached_input_tokens','output_tokens'))
        usage_events.append(dict(task=record['task'],repeat=record['repeat'],arm=record['arm'],
            events=terminals,required_usage_present=required_usage(record.get('usage'))))
        for index,row in enumerate(record['trace']):
            matches=[text for text,*_ in outputs if sha(text.encode())==row['delivered_bytes_sha256']]
            visible=matches[0] if matches else ''
            raw=originals.get(row['original_bytes_sha256'])
            recovered=bool(raw and raw.stat().st_size==row['raw_bytes'] and sha(raw.read_bytes())==row['original_bytes_sha256'])
            if record['activation']['passed'] and row['changed']:
                assert recovered and matches
            emission.append(dict(task=record['task'],repeat=record['repeat'],arm=record['arm'],
                diagnostic_index=index,exit_code=row['exit_code'],eligible_before_compression=row['eligible'],
                changed=row['changed'],reason=row['reason'],raw_bytes=row['raw_bytes'],delivered_bytes=row['visible_bytes'],
                local_original_tokens=row['raw_text_tokens'],local_delivered_tokens=row['visible_text_tokens'],
                exact_transcript_bytes_matched=bool(matches),original_sha256=row['original_bytes_sha256'],
                delivered_sha256=row['delivered_bytes_sha256'],raw_backup_verified=recovered,
                raw_backup=str(raw.relative_to(ROOT)) if raw else None,
                required_markers=row.get('required_markers',[]),
                required_markers_retained=all(m in visible for m in row.get('required_markers',[]))))
        stderr=(directory/'agent-stderr.log').read_text()
        unexpected=[line for line in stderr.splitlines() if line.strip() and 'Refusing to create helper binaries under temporary dir' not in line]
        warnings.append(dict(task=record['task'],repeat=record['repeat'],arm=record['arm'],
            stderr_sha256=sha(stderr.encode()),stderr_lines=len(stderr.splitlines()),
            known_helper_alias_warnings=sum('Refusing to create helper binaries under temporary dir' in line for line in stderr.splitlines()),
            unexpected_stderr_lines=len(unexpected),billing_or_retry_warning_observed=any(
                word in stderr.lower() for word in ('retrying','reconnecting','billing','payment','credits','quota','usage limit','api key'))))
    pair_rows=paired(data)
    for pair in pair_rows:
        if pair['complete']:
            for key in ('initial_revision','seed_revision','initial_files_sha256','prompt_sha256'):
                assert pair['baseline'][key]==pair['optimized'][key]
    summary=summarize(data)
    observed={}
    for arm in ('baseline','optimized'):
        records=[r for r in data['records'] if r['arm']==arm]
        valid=[r for r in records if required_usage(r.get('usage'))]
        observed[arm]=dict(recorded_attempts=len(records),reported_attempts=len(valid),
            input_tokens=sum(r['usage']['input_tokens'] for r in valid),
            cached_input_tokens=sum(r['usage']['cached_input_tokens'] for r in valid),
            output_tokens=sum(r['usage']['output_tokens'] for r in valid),
            total_tokens=sum(r['total_tokens'] for r in valid),
            cli_wall_seconds=sum(r.get('cli_session_wall_seconds') or 0 for r in records),
            harness_wall_seconds=sum(r['metrics']['wall_seconds'] for r in records),
            verification_wall_seconds=sum(r['verification_metrics']['wall_seconds'] for r in records),
            compressor_seconds=sum(r['compressor_seconds'] for r in records),
            wrapper_overhead_seconds=sum(r['wrapper_overhead_seconds'] for r in records),
            independent_check_passes=sum(r['task_check_success'] for r in records),
            valid_completions=sum(r['success'] for r in records))
    accuracy_regressions=sum(p['complete'] and p['baseline']['task_check_success'] and not p['optimized']['task_check_success'] for p in pair_rows)
    complete_usage=(len(data['records'])==24 and all(required_usage(r.get('usage')) for r in data['records']))
    fact=dict(protocol='phase3-v1',approved_plan_sha256=APPROVED,model_requested=plan['model'],reasoning_effort='medium',
        sessions_started=data['live_sessions_started'],planned_sessions=24,records_retained=len(data['records']),
        stop_reason=data.get('stop_reason') or ledger.get('stop_reason'),observed_usage=observed,
        all_scheduled_provider_usage_complete=complete_usage,
        net_token_reduction=(observed['baseline']['total_tokens']-observed['optimized']['total_tokens']) if complete_usage else None,
        net_token_reduction_fraction=summary['aggregate']['all_scheduled_provider_total_savings_fraction'],
        actual_independent_check_regressions=accuracy_regressions,
        task_cluster_bootstrap_95ci=summary['aggregate']['task_cluster_bootstrap_95ci'],
        no_harness_retries=True,hidden_provider_retries_auditable=False,
        actual_monetary_cost=None,actual_money_saved=None,api_equivalent_cost_estimate=None,
        additional_sessions_started=0,automatic_resumption_authorized=False,
        frozen_preparation_and_source_files_unchanged=len(snapshot['files']))
    assert not EXPORT.exists(), 'refusing evidence overwrite'
    EXPORT.mkdir()
    for name in ('results.json','summary.json','per-session.csv','per-pair.csv','plan.json','execution-ledger.json'):
        shutil.copyfile(RUN/name,EXPORT/name)
    shutil.copyfile(RUN/'report.md',EXPORT/'harness-report.md')
    write(EXPORT/'pilot-summary.json',fact)
    write(EXPORT/'provider-usage.json',usage_events)
    write(EXPORT/'model-visible-evidence.json',emission)
    write(EXPORT/'verification.json',verification)
    write(EXPORT/'warnings.json',warnings)
    write(EXPORT/'reporting-notes.json',dict(live_execution_affected=False,
        initial_export_failure='Exporter prepended src to sys.path, exposing source egg-info version 0.2.0 instead of installed distribution metadata 0.1.1 and tripping the strict environment check.',
        correction='Removed the exporter path override; use the same installed editable package context as the approved CLI. No frozen plan/source/data was changed.',
        extra_model_sessions=0))
    write(EXPORT/'planned-slots.json',[dict(slot,status=('recorded' if i<len(data['records']) else 'started_without_record' if i<len(ledger['attempts']) else 'unstarted')) for i,slot in enumerate(slots)])
    with (EXPORT/'per-output.csv').open('x',newline='') as stream:
        columns=['task','repeat','arm','diagnostic_index','exit_code','eligible_before_compression','changed','reason',
            'raw_bytes','delivered_bytes','local_original_tokens','local_delivered_tokens','exact_transcript_bytes_matched','raw_backup_verified']
        writer=csv.DictWriter(stream,fieldnames=columns)
        writer.writeheader()
        writer.writerows({k:r[k] for k in columns} for r in emission)
    # Report construction is completed below; no live call is possible here.
    report(data,plan,summary,fact,emission,warnings,pair_rows)
    write(EXPORT/'artifact-manifest.json',dict(approved_plan_sha256=APPROVED,sessions_started=data['live_sessions_started'],
        files={p.name:sha(p.read_bytes()) for p in sorted(EXPORT.iterdir()) if p.is_file()},
        exporter_sha256=sha(Path(__file__).read_bytes())))
    print(json.dumps(fact,indent=2))


def report(data,plan,summary,fact,emission,warnings,pair_rows):
    aggregate=summary['aggregate']
    b,o=fact['observed_usage']['baseline'],fact['observed_usage']['optimized']
    complete=fact['all_scheduled_provider_usage_complete']
    saved=fact['net_token_reduction']
    fraction=fact['net_token_reduction_fraction']
    def pct(value):
        return 'unavailable' if value is None else f'{100*value:.2f}%'
    def fmt(value):
        return 'unavailable' if value is None else f'{value:,}'
    source=aggregate['baseline']['provider_reported_usage']
    target=aggregate['optimized']['provider_reported_usage']
    lines=['# Issue #5 — phase3-v1 live benchmark results','',
        f"**{data['live_sessions_started']}/24 sessions started; {len(data['records'])} records preserved.** Stop reason: `{fact['stop_reason']}`.",'',
        f"All-scheduled provider input-plus-output reduction: **{fmt(saved)} tokens ({pct(fraction)})**."
        if complete else 'The campaign is incomplete or has missing usage: all-scheduled token totals and savings remain **unavailable**. Observed subtotals below are not a completed-campaign estimate.',
        '',f"Independent correctness regressions: {fact['actual_independent_check_regressions']}. Protocol-valid completion regressions: {aggregate['regressions']}.",'',
        '## Actual provider-reported usage','',
        '| Token category, all scheduled sessions | Baseline | Optimized |','|---|---:|---:|']
    for label,key in [('Input','input_tokens'),('Cached input (included in input)','cached_input_tokens'),
                      ('Output','output_tokens'),('Reasoning (reported breakdown)','reasoning_tokens'),('Cache writes','cache_write_tokens')]:
        lines.append(f'| {label} | {fmt(source[key])} | {fmt(target[key])} |')
    lines += [f"| **Total: input + output** | **{fmt(aggregate['baseline']['provider_total_input_plus_output'])}** | **{fmt(aggregate['optimized']['provider_total_input_plus_output'])}** |",'',
        'Source: original `turn.completed.usage` events in [provider-usage.json](provider-usage.json), cross-checked against each session record. These are CLI-exposed provider usage fields, not local token estimates or billing statements. Total is defined as input plus output; cached input and reasoning are not added again. No instructions, metadata, footers, recovery operations or repeated context have been subtracted to improve savings. Hidden request framing cannot be independently itemized.','',
        f"Observed reported subtotals: baseline {b['reported_attempts']}/{b['recorded_attempts']} recorded attempts, {b['total_tokens']:,} input-plus-output tokens; optimized {o['reported_attempts']}/{o['recorded_attempts']} recorded attempts, {o['total_tokens']:,} tokens. Missing or unstarted sessions are not assigned zero usage.",'',
        '## Per-task results','',
        '| Task | Origin | Independent checks passed B / O | Valid completions B / O | Actual total tokens B / O | Reduction | Activation failures B / O |',
        '|---|---|---:|---:|---:|---:|---:|']
    for task,group in summary['per_task'].items():
        rb=[r for r in data['records'] if r['task']==task and r['arm']=='baseline']
        ro=[r for r in data['records'] if r['task']==task and r['arm']=='optimized']
        bg,og=group['baseline'],group['optimized']
        origin='new holdout' if task.startswith('phase3-') else 'unrun pilot-v1'
        lines.append(f"| {task} | {origin} | {sum(r['task_check_success'] for r in rb)}/{len(rb)} / {sum(r['task_check_success'] for r in ro)}/{len(ro)} | {bg['successful_attempts']}/2 / {og['successful_attempts']}/2 | {fmt(bg['provider_total_input_plus_output'])} / {fmt(og['provider_total_input_plus_output'])} | {pct(group['all_scheduled_provider_total_savings_fraction'])} | {bg['activation_failures']} / {og['activation_failures']} |")
    lines += ['',f"Complete pairs: {aggregate['observed_complete_pairs']}/12; both conditions valid: {aggregate['both_successful_pairs']}; both failed: {aggregate['both_failed_pairs']}; improvements: {aggregate['improvements']}; token-increase pairs: {aggregate['token_increase_pairs']}.",
        f"Both-successful-pairs reduction: {pct(aggregate['both_successful_pairs_provider_total_savings_fraction'])}. Successful optimizations: {aggregate['successful_optimizations']}. A cheaper failed task is retained in observed usage but never counted as a successful optimization.",'',
        'Trial-level values, including increases and failures, are retained in [per-pair.csv](per-pair.csv). Per-origin summaries remain separate in [summary.json](summary.json). The earlier activation-v2 9.01% result is historical evidence and is not pooled into this campaign.','',
        '## Model-visible diagnostic delivery','',
        '| Condition | Routed diagnostic outputs | Eligible originals | Changed outputs | Exact transcript matches | Verified original backups |',
        '|---|---:|---:|---:|---:|---:|']
    for arm in ('baseline','optimized'):
        rows=[r for r in emission if r['arm']==arm]
        lines.append(f"| {arm} | {len(rows)} | {sum(r['eligible_before_compression'] for r in rows)} | {sum(r['changed'] for r in rows)} | {sum(r['exact_transcript_bytes_matched'] for r in rows)} | {sum(r['raw_backup_verified'] for r in rows)} |")
    lines += ['',
        'Every trace is independently re-audited against actual Codex command-result bytes and preserved original logs. Exact hashes, exit codes and generic diagnostic markers are in [model-visible-evidence.json](model-visible-evidence.json); task-specific markers and independent private/public results are checked again in [verification.json](verification.json). A footer alone is insufficient. Model-visible means the command-result transcript boundary, not independently observable internal model attention.','',
        'Baseline output must match its original bytes. Short-control activation means unchanged output rather than compression. Compiler diagnostics below the threshold pass through; eligible longer pytest results may compress. Initial failure and post-edit diagnostics are required. Remaining eligible unwrapped diagnostic outputs are audited for bypass; source readers and unsupported/short outputs are excluded by the frozen scope policy. Original eligibility is determined before compression, never from the shortened output length.','',
        'Local diagnostic counts in JSON/CSV include footers and are separately labeled `o200k_base` counts. That encoding is not independently verified as the requested model tokenizer. They are not session-level estimates and do not supply missing provider usage. The actual session reduction above already includes any extra agent reads, raw-log recovery, tool framing and integration overhead.','',
        'The short-output control transforms no diagnostic text. Any session-token difference on that control cannot be credited to text compression; different agent trajectories and serialization/cache/service variability remain possible explanations. Its observed usage differences are retained in the primary aggregate rather than selected away, and limit a causal interpretation of the aggregate.','',
        '## Runtime and compressor overhead','',
        '| Measurement, observed attempts | Baseline | Optimized |','|---|---:|---:|',
        f"| CLI session wall time | {b['cli_wall_seconds']:.3f} s | {o['cli_wall_seconds']:.3f} s |",
        f"| Harness session measurement | {b['harness_wall_seconds']:.3f} s | {o['harness_wall_seconds']:.3f} s |",
        f"| Independent grading | {b['verification_wall_seconds']:.3f} s | {o['verification_wall_seconds']:.3f} s |",
        f"| Compression work | {b['compressor_seconds']:.6f} s | {o['compressor_seconds']:.6f} s |",
        f"| Wrapper delivery overhead | {b['wrapper_overhead_seconds']:.6f} s | {o['wrapper_overhead_seconds']:.6f} s |",'',
        'CLI wall time includes process startup, network/model latency and all integration effects. Harness time also includes response parsing/auditing; independent grading is separate. Compressor/delivery timers exclude the wrapped command, module imports, tokenizer startup and telemetry serialization. CPU and sampled process-tree RSS are retained in JSON; sampling can double-count shared memory/miss short-lived children and measures no provider GPU resources.','',
        '## Failures, regressions and warnings','']
    negatives=[r for r in data['records'] if not r['success'] or not required_usage(r.get('usage'))]
    if not negatives:
        lines.append('No failed recorded task, missing required usage or failed activation was observed. This does not establish zero failure risk.')
    for r in negatives:
        lines.append(f"- {r['task']} trial {r['repeat']+1} {r['arm']}: independent checks={r['task_check_success']}; activation failures={r['activation']['failures']}; error={r.get('error')}; usage present={required_usage(r.get('usage'))}.")
    for p in pair_rows:
        if p['complete'] and savings([p]) is not None and savings([p])<0:
            lines.append(f"- Token increase: {p['task']} trial {p['repeat']+1}, {p['baseline']['total_tokens']:,} → {p['optimized']['total_tokens']:,} ({pct(-savings([p]))} more). Both conditions valid={p['both_successful']}.")
    lines += ['',f"Known temporary CODEX_HOME helper-alias warnings: {sum(w['known_helper_alias_warnings'] for w in warnings)}. Unexpected stderr lines: {sum(w['unexpected_stderr_lines'] for w in warnings)}. Sessions with observed billing/retry warning markers: {sum(w['billing_or_retry_warning_observed'] for w in warnings)}.",
        'Warning hashes/classification are in [warnings.json](warnings.json); full stderr stays private. The helper warning is explicitly allowed by the frozen protocol; actual relative launchers do not use those aliases. No harness retry, automatic resumption, replacement model, API-key fallback, purchase or top-up is authorized. Hidden provider retries are not auditable.','',
        '## Uncertainty and limitations','',
        summary['uncertainty'],'',
        'Task-cluster 95% intervals: `'+json.dumps(fact['task_cluster_bootstrap_95ci'])+'`. Provider savings intervals use fractions, so multiply by 100 for percentage points. Intervals are unavailable if the campaign or required usage is incomplete. The two repeats/conditions stay together when resampling each task cluster; trials are not treated as independent tasks.','',
        'The four remaining pilot tasks were exposed during preparation; the two new tasks were held out from prior agent evaluations and safeguard tuning, then exposed by this protocol. All six are constructed disposable workloads, not an external field sample. Sampling precision/generalization remains limited. Cache warming, service/model variability, order and different agent actions can affect aggregate usage and latency. The primary result is descriptive paired usage, not an isolated causal effect of compression alone.','',
        'Only controlled explicit-wrapper effectiveness is measured. Automatic-hook discovery and voluntary skill adoption are not evaluated. The requested model is gpt-6.1-terra at medium reasoning with the pinned CLI; provider usage does not independently attest the served model when no model identifier is emitted.','',
        'Authentication used existing ChatGPT Plus. Allowance or existing credits may be consumed. No invoice/balance/billing statement was obtained, so actual monetary cost and actual money saved remain unknown. No API-equivalent cost calculation is included. Token reductions must not be presented as subscription cash savings.','',
        '## Evidence, reproducibility and scope','',
        f"Approved plan SHA-256: `{APPROVED}`. The exporter verified {fact['frozen_preparation_and_source_files_unchanged']} snapshotted files unchanged, including historical results and validated source. No compression algorithm, frozen task, prompt, schedule or generation condition was changed during execution.",'',
        '[results.json](results.json), [summary.json](summary.json), [pilot-summary.json](pilot-summary.json), [provider-usage.json](provider-usage.json), [plan.json](plan.json), [execution-ledger.json](execution-ledger.json), [per-session.csv](per-session.csv), [per-pair.csv](per-pair.csv) and [per-output.csv](per-output.csv) preserve numeric results. [planned-slots.json](planned-slots.json) retains every unstarted/partial slot. The unmodified generic [harness report](harness-report.md) is retained as execution evidence; this report records actual approval/execution status.','',
        'Complete selected non-reasoning events, stderr, synthetic repairs/diffs, grading logs and original diagnostic bytes are retained under ignored `benchmark-results/phase3-v1/live/private-evidence/`. Original footer paths were valid during the agent sessions; after disposable clone cleanup use the preserved backup mappings. Public exports contain only synthetic task definitions, statuses, measurements and hashes; no credentials, private user prompts or sensitive logs are exported. The exporter `benchmarks/phase3-v1/summarize-live.py` starts no agents and refuses overwrites.','',
        'An initial offline export failed the environment check because its src-path override exposed source egg-info metadata instead of the installed distribution metadata used by the approved CLI. The override was removed. [reporting-notes.json](reporting-notes.json) preserves the reporting failure; the approved implementation, live data and session count were unchanged.','',
        'No session beyond the approved schedule is authorized or started. No push, publication, release or issue closure was performed. Preserve all negative and incomplete results; further runs or public README claims require a separate review/approval.','']
    (EXPORT/'report.md').write_text('\n'.join(lines),encoding='utf-8')


if __name__=='__main__':
    main()
