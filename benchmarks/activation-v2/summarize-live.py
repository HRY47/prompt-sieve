"""Offline audit/export of the approved activation-v2 run. Starts no agents.

Run from the repository root with .venv/bin/python. Refuses to overwrite evidence.
"""
from __future__ import annotations

import csv
import hashlib
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from promptsieve.benchmark.activation import audit
from promptsieve.benchmark.harness import validate_plan, visible_outputs
from promptsieve.benchmark.observe import eligibility

APPROVED = "11cfd1eb92b812994fe477ceb9d0d9dc4f2b19ab613d617bb2a513d6edead4b6"
RUN = ROOT / "benchmark-results/activation-v2/live"
PRIVATE = Path("/tmp/benchmark-results/promptsieve-activation-v2-evidence")
BACKUP = ROOT / "benchmark-results/activation-v2/private-evidence"
EXPORT = ROOT / "benchmarks/activation-v2/live-results"


def sha(value):
    return hashlib.sha256(value).hexdigest()


def write(path, value):
    with path.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(value, indent=2) + "\n")


def main():
    data = json.loads((RUN / "results.json").read_text())
    ledger_path = RUN.with_name("live-execution-ledger.json")
    ledger = json.loads(ledger_path.read_text())
    plan = json.loads((RUN / "plan.json").read_text())
    validate_plan(plan)
    assert data["plan_sha256"] == plan["plan_sha256"] == APPROVED
    assert ledger["plan_sha256"] == APPROVED and not ledger["stop_reason"]
    assert len(ledger["attempts"]) == data["sessions_started"] == 2
    assert [r["arm"] for r in data["records"]] == ["baseline", "optimized"]
    assert not data.get("stop_reason")
    assert all(r["success"] and r["check"]["private_passed"] and r["check"]["public_passed"]
               and r["check"]["immutable_files_ok"] for r in data["records"])
    assert all(a["exit_code"] == 0 and not a["timed_out"] and a["wall_seconds"] < 180
               for a in ledger["attempts"])
    assert len({r["initial_revision"] for r in data["records"]}) == 1
    assert len({r["initial_files_sha256"] for r in data["records"]}) == 1
    assert len({r["prompt_sha256"] for r in data["records"]}) == 1

    # Preserve all pre-execution preparation, historical data and implementation.
    snapshot = json.loads((RUN.parent / "pre-execution-snapshot.json").read_text())
    for name, expected in snapshot["preparation_and_source_sha256"].items():
        assert sha((ROOT / name).read_bytes()) == expected, name

    evidence, rows, usage_events, warnings = [], [], {}, []
    public_checks, conditions = {}, {}
    for record, attempt in zip(data["records"], ledger["attempts"]):
        arm = record["arm"]
        directory = PRIVATE / f"pair-0-{arm}-0"
        events = json.loads((directory / "agent-events.json").read_text())
        outputs = visible_outputs(events, "codex")
        # Re-audit the reconciled trace, including every unwrapped command output.
        final_audit = audit(record["trace"], arm, outputs)
        assert final_audit["passed"], final_audit
        terminals = [e for e in events if e.get("type") == "turn.completed"]
        assert len(terminals) == 1
        usage_events[arm] = terminals[0]
        assert all(terminals[0]["usage"][k] == record["usage"][k]
                   for k in ("input_tokens", "output_tokens", "cached_input_tokens"))
        originals = {sha(p.read_bytes()): p for p in directory.glob("original-tool-output-*.log")}
        command_items = [e["item"] for e in events if e.get("type") == "item.completed"
                         and (e.get("item") or {}).get("type") == "command_execution"]
        routed = [r for r in record["trace"] if r.get("protocol") == "activation-v2"]
        assert len(routed) == 2
        for phase, trace in zip(("initial_failure", "after_agent_repair"), routed):
            matches = [item for item in command_items
                       if sha(item.get("aggregated_output", "").encode()) == trace["delivered_bytes_sha256"]]
            assert len(matches) == 1  # Stronger than footer or whitespace matching.
            item = matches[0]
            output = item["aggregated_output"]
            assert all(m in output for m in trace["required_markers"])
            assert item["exit_code"] == trace["exit_code"] == (1 if phase == "initial_failure" else 0)
            recovered = originals.get(trace["original_bytes_sha256"])
            if arm == "optimized":
                assert recovered and recovered.stat().st_size == trace["raw_bytes"]
                assert trace["changed"] and trace["recovery_verified"]
                assert trace["visible_bytes"] < trace["raw_bytes"]
            else:
                assert not trace["changed"]
                assert trace["original_bytes_sha256"] == trace["delivered_bytes_sha256"]
            evidence.append(dict(arm=arm, phase=phase, command_item_id=item.get("id"),
                command_exit_code=item["exit_code"], matching="exact UTF-8 bytes SHA-256",
                transcript_output_sha256=trace["delivered_bytes_sha256"],
                original_sha256=trace["original_bytes_sha256"],
                original_bytes=trace["raw_bytes"], delivered_bytes=trace["visible_bytes"],
                diagnostics=trace["required_markers"], diagnostics_verified=True,
                footer_present=trace["footer_present"],
                original_evidence_backup=(str(BACKUP.relative_to(ROOT) / directory.name / recovered.name)
                                          if recovered else "unchanged output retained in private agent-events.json")))
        stderr = (directory / "agent-stderr.log").read_text()
        assert all("Refusing to create helper binaries under temporary dir" in line
                   for line in stderr.splitlines())
        warnings.append(dict(arm=arm, count=len(stderr.splitlines()), stderr_sha256=sha(stderr.encode()),
            classification="known temporary CODEX_HOME helper-alias warning", billing_warning=False,
            effect="relative diagnostic launcher used successfully; no fallback"))
        # Eligibility is assessed before compression. Matching shortened output
        # is naturally below the threshold and must retain its original status.
        routed_eligibility = {r["delivered_bytes_sha256"]:r["eligible"] for r in routed}
        eligible_outputs = [o for o in outputs
                            if routed_eligibility.get(sha(o[0].encode()), eligibility(o[0])[0])]
        assert len(eligible_outputs) == 2  # No eligible output bypassed routing.
        usage = record["usage"]
        row = dict(arm=arm, actual_input_tokens=usage["input_tokens"],
            actual_output_tokens=usage["output_tokens"], actual_cached_input_tokens=usage["cached_input_tokens"],
            actual_uncached_input_tokens=usage["uncached_input_tokens"], actual_reasoning_tokens=usage["reasoning_tokens"],
            actual_cache_write_tokens=usage["cache_write_tokens"],
            actual_total_input_plus_output_tokens=usage["input_tokens"]+usage["output_tokens"],
            cli_session_wall_seconds=attempt["wall_seconds"], harness_wall_seconds=record["metrics"]["wall_seconds"],
            verification_wall_seconds=record["verification_metrics"]["wall_seconds"],
            compressor_seconds=sum(t.get("compression_seconds", 0) for t in routed),
            wrapper_overhead_seconds=sum(t.get("overhead_seconds", 0) for t in routed),
            success=record["success"], private_passed=record["check"]["private_passed"],
            public_passed=record["check"]["public_passed"], activation_passed=final_audit["passed"],
            eligible_outputs=len(eligible_outputs), verified_compressed_outputs=final_audit["verified_compressed_outputs"],
            ineligible_command_outputs=len(outputs)-len(eligible_outputs),
            local_diagnostic_original_tokens=sum(t["raw_text_tokens"] for t in routed),
            local_diagnostic_delivered_tokens=sum(t["visible_text_tokens"] for t in routed))
        rows.append(row)
        public_checks[arm] = dict(independent_checks=record["check"], final_activation_audit=final_audit,
            command_output_count=len(outputs), ineligible_reason="below_min_chars",
            final_subject_sha256=sha((directory / "subject.py").read_bytes()))
        conditions[arm] = row

    baseline, optimized = rows
    saved = baseline["actual_total_input_plus_output_tokens"]-optimized["actual_total_input_plus_output_tokens"]
    percent = 100*saved/baseline["actual_total_input_plus_output_tokens"]
    latency_saved = baseline["cli_session_wall_seconds"]-optimized["cli_session_wall_seconds"]
    summary = dict(protocol="activation-v2", approved_plan_sha256=APPROVED, sessions_started=2,
        task="pilot-junit-summary", distinct_tasks=1, repeats=1, model_requested=plan["model"],
        reasoning_effort_requested=plan["reasoning_effort"], actual_usage_source="codex.turn.completed.usage",
        actual_usage_independently_billing_audited=False,
        conditions=conditions, saved_input_plus_output_tokens=saved, saved_percent=percent,
        total_definition="reported input_tokens + output_tokens; do not add cached input or reasoning again",
        accounting="Actual aggregate usage includes model-visible instructions, commands, output, footers and repeated context; no local-token proxy substituted.",
        cli_seconds_saved=latency_saved, cli_seconds_saved_percent=100*latency_saved/baseline["cli_session_wall_seconds"],
        both_independent_checks_passed=True, accuracy_regressions_observed=0, activation_failures=0,
        automatic_retries=0, replacement_models=0, billing_warnings_observed=0,
        warnings=warnings, actual_monetary_cost=None, actual_money_saved=None, api_equivalent_cost_estimate=None,
        automatic_hook_or_skill_adoption_measured=False,
        uncertainty="One non-repeated pair on a reused task; no population interval or general causal savings estimate.",
        preparation_and_source_unchanged=True, snapshot_files_verified=len(snapshot["preparation_and_source_sha256"]),
        model_sessions_authorized_remaining=0, future_sessions_require_new_approval=True)

    assert not EXPORT.exists() and not BACKUP.exists(), "refusing overwrite"
    shutil.copytree(PRIVATE, BACKUP)
    for path in [BACKUP, *BACKUP.rglob("*")]:
        path.chmod(0o700 if path.is_dir() else 0o600)
    assert {str(p.relative_to(PRIVATE)):sha(p.read_bytes()) for p in PRIVATE.rglob("*") if p.is_file()} == {
        str(p.relative_to(BACKUP)):sha(p.read_bytes()) for p in BACKUP.rglob("*") if p.is_file()}
    EXPORT.mkdir()
    for source, name in ((RUN / "results.json", "results.json"), (RUN / "results.csv", "results.csv"),
                         (RUN / "report.md", "harness-report.md"), (RUN / "plan.json", "plan.json"),
                         (ledger_path, "execution-ledger.json")):
        shutil.copyfile(source, EXPORT / name)
    write(EXPORT / "summary.json", summary)
    write(EXPORT / "provider-usage.json", usage_events)
    write(EXPORT / "model-visible-evidence.json", evidence)
    write(EXPORT / "verification.json", public_checks)
    write(EXPORT / "warnings.json", warnings)
    write(EXPORT / "reporting-notes.json", dict(live_execution_affected=False,
        initial_export_attempt="assertion failed before writing exports: classified already-compressed visible length as original eligibility",
        correction="Use pre-compression telemetry for exact-matched outputs; check other visible outputs independently for bypasses.",
        model_sessions_added=0, raw_live_results_modified=False))
    with (EXPORT / "per-session.csv").open("x", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    with (EXPORT / "per-output.csv").open("x", newline="", encoding="utf-8") as stream:
        keys = ["arm", "phase", "command_exit_code", "original_bytes", "delivered_bytes",
                "transcript_output_sha256", "original_sha256", "diagnostics_verified", "footer_present"]
        writer = csv.DictWriter(stream, fieldnames=keys)
        writer.writeheader()
        writer.writerows({k:r[k] for k in keys} for r in evidence)

    table = "\n".join(f"| {label} | {baseline[key]:,} | {optimized[key]:,} |" for label,key in (
        ("Input", "actual_input_tokens"), ("Cached input (included in input)", "actual_cached_input_tokens"),
        ("Uncached input", "actual_uncached_input_tokens"), ("Output", "actual_output_tokens"),
        ("Reasoning (reported separately)", "actual_reasoning_tokens"), ("Cache writes", "actual_cache_write_tokens"),
        ("Total: input + output", "actual_total_input_plus_output_tokens")))
    text = f"""# Issue #5 — activation-v2 live results

**Both approved sessions passed.** Optimized input plus output was **{saved:,} tokens
lower ({percent:.2f}%)**. Both eligible diagnostic outputs were verified compressed
in the real Codex command transcript, retained the required diagnostics, and had
byte-verified recoverable originals. Baseline outputs were unchanged.

## Actual usage

| Codex/provider-reported tokens | Baseline | Optimized |
|---|---:|---:|
{table}

Source: the original `turn.completed.usage` events in
[provider-usage.json](provider-usage.json). These are CLI-exposed provider usage
fields, not locally estimated token counts or billing statements. Total is
defined as reported input plus output; cached input and reasoning are not added
again. The observed reduction includes all model-visible integration instructions,
command framing, output footers, repeated context and the agent's extra operations.
No overhead has been subtracted to improve the result. Separate hidden framing
cannot be itemized independently from the aggregate usage.

Reasoning rose from 30 to 35 tokens. The optimized agent made six shell calls
versus three in baseline, including extra short repository/test inspections.
This is a descriptive paired result, not proof that compression alone caused all
of the reduction. Generation is nondeterministic and the fixed baseline-first
order may affect cache behavior.

## Activation and correctness

The two sessions used `gpt-6.1-terra`, medium reasoning, the identical prompt and
initial Git revision `{data['records'][0]['initial_revision']}`. The implementation
and approved plan SHA `{APPROVED}` remained unchanged. Both used fresh disposable
clones and ephemeral ChatGPT Plus configuration; no skill or optional automatic
hook was loaded. No replacement model or contradictory model field was reported;
the usage event does not independently attest the served model.

This is **one reused JUnit task attempted in two conditions**, not two distinct
tasks or a held-out general coding benchmark. Both sessions passed the private
checks, trusted public checks (121 cases), and immutable-file checks. There were
no observed accuracy regressions. The initial failing diagnostic returned 1;
the repaired diagnostic returned 0 in both conditions. No retry or fallback ran.

The offline post-run audit matched all four diagnostic outputs using exact
UTF-8 byte hashes, stronger than merely detecting a footer. Optimized outputs
were 10,895 → 1,582 bytes before repair and 10,068 → 660 bytes after repair.
The failure name, AssertionError and `1 failed`/`120 passed` summary survived;
the repaired `121 passed` summary survived. The saved originals match their
original byte hashes. The other four optimized command outputs were below the
size threshold (including one empty result); no eligible output bypassed routing.
Optimized compression coverage was **2/2 eligible outputs (100%)**. Baseline
retained both eligible originals; its source read was also below the threshold.

See [model-visible-evidence.json](model-visible-evidence.json) for per-output
hashes, retained diagnostics and backup mappings, and
[verification.json](verification.json) for independent checks and the final audit.
Model-visible evidence means the Codex command-result transcript boundary;
the model's internal attention or interpretation is not independently observable.
Original footer paths were valid during the sessions. Disposable directories
were then removed; originals and complete selected non-reasoning event evidence
are retained privately under `benchmark-results/activation-v2/private-evidence/`,
with a second copy under `/tmp/benchmark-results/promptsieve-activation-v2-evidence`.

## Local token estimates, kept separate

The cached `o200k_base` tokenizer counted optimized diagnostic text at
{optimized['local_diagnostic_original_tokens']:,} original tokens versus
{optimized['local_diagnostic_delivered_tokens']:,} delivered tokens, including
footers. Baseline diagnostic text totaled {baseline['local_diagnostic_delivered_tokens']:,}.
These local text counts are not validated target-model counts, whole-request
savings, or provider usage, and are not used to derive the actual reduction above.

## Runtime and overhead

| Measurement | Baseline | Optimized |
|---|---:|---:|
| CLI session wall time | {baseline['cli_session_wall_seconds']:.3f} s | {optimized['cli_session_wall_seconds']:.3f} s |
| Harness session measurement | {baseline['harness_wall_seconds']:.3f} s | {optimized['harness_wall_seconds']:.3f} s |
| Independent verification | {baseline['verification_wall_seconds']:.3f} s | {optimized['verification_wall_seconds']:.3f} s |
| Compression work | 0 ms | {1000*optimized['compressor_seconds']:.3f} ms |
| Measured wrapper delivery overhead | {1000*baseline['wrapper_overhead_seconds']:.3f} ms | {1000*optimized['wrapper_overhead_seconds']:.3f} ms |

Optimized CLI wall time was {latency_saved:.3f} seconds lower
({summary['cli_seconds_saved_percent']:.2f}%). Both were below the 180-second cap;
summed CLI time was {baseline['cli_session_wall_seconds']+optimized['cli_session_wall_seconds']:.3f} seconds.
The harness measurement also includes parsing/reconciliation; independent grading
is separate. Wrapper timers exclude command time, imports/process startup,
tokenization and telemetry serialization. Total CLI wall time includes those
integration effects. Timing has one observation per condition and includes
network/service variability; no latency distribution or reliable performance
improvement estimate can be claimed.

Sampled process-tree peak RSS was 505.75 MiB baseline versus 509.25 MiB optimized.
JSON retains CPU/resource measurements. These are local process-tree samples,
can double-count shared pages and miss short-lived children, and say nothing
about provider GPU resources. No resource savings claim is supported.

## Failures, warnings and billing

No task failure, activation failure, timeout, reported retry, replacement model,
API fallback, purchase, top-up or Claude session occurred. No billing/allowance
warning was observed. Each CLI emitted one known warning that helper aliases
could not be created under the temporary CODEX_HOME. Both used the explicit
relative diagnostic launcher successfully; no delivery fallback occurred.
[warnings.json](warnings.json) preserves the classification and private stderr hashes.

Authentication was the existing ChatGPT Plus login. Usage allowance and existing
credits may have been consumed. No billing statement or balance was obtained:
**actual monetary cost and actual money saved are unknown**. No API-equivalent
price estimate was computed for this activation test. Do not translate the
token reduction into a subscription cash-savings claim.

## Reproducibility and scope

[plan.json](plan.json), [execution-ledger.json](execution-ledger.json),
[results.json](results.json), [per-session.csv](per-session.csv) and
[per-output.csv](per-output.csv) preserve the configuration and measurements.
The unmodified generic [harness report](harness-report.md) is included; its generic
five-task/oracle limitations are template text, while this report describes the
actual one-task, real-agent protocol. The exporter is
`benchmarks/activation-v2/summarize-live.py`; it starts no models and refuses
overwrites. It verified all {len(snapshot['preparation_and_source_sha256'])} snapshotted
preparation/source files unchanged and checked both original-log backups.
No core algorithms, frozen preparation, previous pilot or fixture results changed.
No credentials, private prompts or sensitive logs are exported in these public
results. Full selected events, synthetic task repairs/diffs and original logs
remain in the ignored private evidence backup.

An initial offline export assertion incorrectly tested the shortened output's
length to determine original eligibility. The exporter was corrected to use
pre-compression telemetry for exact-matched outputs and independently inspect
unrouted outputs. [reporting-notes.json](reporting-notes.json) preserves this
reporting failure; live results and activation checks were unchanged and no
additional session was run.

This establishes controlled wrapper activation and successful task completion in
one pair. It does not establish automatic-hook/skill adoption, general savings,
or an uncertainty interval. It supports considering a separately approved,
repeated held-out evaluation; it does not justify broad README claims. Exactly
two sessions ran. **No expansion is authorized or started; wait for new approval.**
"""
    (EXPORT / "report.md").write_text(text, encoding="utf-8")
    print(json.dumps(dict(export=str(EXPORT.relative_to(ROOT)), sessions=2,
        saved_tokens=saved, saved_percent=percent, all_checks_passed=True)))


if __name__ == "__main__":
    main()
