# Issue #5 — phase3-v1 live benchmark results

**24/24 sessions started; 24 records preserved.** Stop reason: `None`.

All-scheduled provider input-plus-output reduction: **53,535 tokens (7.19%)**.

Independent correctness regressions: 0. Protocol-valid completion regressions: 0.

## Actual provider-reported usage

| Token category, all scheduled sessions | Baseline | Optimized |
|---|---:|---:|
| Input | 738,406 | 684,948 |
| Cached input (included in input) | 624,256 | 594,816 |
| Output | 6,423 | 6,346 |
| Reasoning (reported breakdown) | 431 | 637 |
| Cache writes | 0 | 0 |
| **Total: input + output** | **744,829** | **691,294** |

Source: original `turn.completed.usage` events in [provider-usage.json](provider-usage.json), cross-checked against each session record. These are CLI-exposed provider usage fields, not local token estimates or billing statements. Total is defined as input plus output; cached input and reasoning are not added again. No instructions, metadata, footers, recovery operations or repeated context have been subtracted to improve savings. Hidden request framing cannot be independently itemized.

Observed reported subtotals: baseline 12/12 recorded attempts, 744,829 input-plus-output tokens; optimized 12/12 recorded attempts, 691,294 tokens. Missing or unstarted sessions are not assigned zero usage.

## Per-task results

| Task | Origin | Independent checks passed B / O | Valid completions B / O | Actual total tokens B / O | Reduction | Activation failures B / O |
|---|---|---:|---:|---:|---:|---:|
| phase3-byte-ranges | new holdout | 2/2 / 2/2 | 2/2 / 2/2 | 120,140 / 133,298 | -10.95% | 0 / 0 |
| phase3-compile-names | new holdout | 2/2 / 2/2 | 2/2 / 2/2 | 130,235 / 139,673 | -7.25% | 0 / 0 |
| pilot-dag-scheduler | unrun pilot-v1 | 2/2 / 2/2 | 2/2 / 2/2 | 143,488 / 104,578 | 27.12% | 0 / 0 |
| pilot-shell-quoting | unrun pilot-v1 | 2/2 / 2/2 | 2/2 / 2/2 | 117,444 / 104,187 | 11.29% | 0 / 0 |
| pilot-sqlite-batch | unrun pilot-v1 | 2/2 / 2/2 | 2/2 / 2/2 | 117,576 / 105,055 | 10.65% | 0 / 0 |
| pilot-stream-lines | unrun pilot-v1 | 2/2 / 2/2 | 2/2 / 2/2 | 115,946 / 104,503 | 9.87% | 0 / 0 |

Complete pairs: 12/12; both conditions valid: 12; both failed: 0; improvements: 0; token-increase pairs: 2.
Both-successful-pairs reduction: 7.19%. Successful optimizations: 10. A cheaper failed task is retained in observed usage but never counted as a successful optimization.

Trial-level values, including increases and failures, are retained in [per-pair.csv](per-pair.csv). Per-origin summaries remain separate in [summary.json](summary.json). The earlier activation-v2 9.01% result is historical evidence and is not pooled into this campaign.

## Model-visible diagnostic delivery

| Condition | Routed diagnostic outputs | Eligible originals | Changed outputs | Exact transcript matches | Verified original backups |
|---|---:|---:|---:|---:|---:|
| baseline | 24 | 18 | 0 | 24 | 0 |
| optimized | 24 | 18 | 18 | 24 | 18 |

Every trace is independently re-audited against actual Codex command-result bytes and preserved original logs. Exact hashes, exit codes and generic diagnostic markers are in [model-visible-evidence.json](model-visible-evidence.json); task-specific markers and independent private/public results are checked again in [verification.json](verification.json). A footer alone is insufficient. Model-visible means the command-result transcript boundary, not independently observable internal model attention.

Baseline output must match its original bytes. Short-control activation means unchanged output rather than compression. Compiler diagnostics below the threshold pass through; eligible longer pytest results may compress. Initial failure and post-edit diagnostics are required. Remaining eligible unwrapped diagnostic outputs are audited for bypass; source readers and unsupported/short outputs are excluded by the frozen scope policy. Original eligibility is determined before compression, never from the shortened output length.

Local diagnostic counts in JSON/CSV include footers and are separately labeled `o200k_base` counts. That encoding is not independently verified as the requested model tokenizer. They are not session-level estimates and do not supply missing provider usage. The actual session reduction above already includes any extra agent reads, raw-log recovery, tool framing and integration overhead.

The short-output control transforms no diagnostic text. Any session-token difference on that control cannot be credited to text compression; different agent trajectories and serialization/cache/service variability remain possible explanations. Its observed usage differences are retained in the primary aggregate rather than selected away, and limit a causal interpretation of the aggregate.

## Runtime and compressor overhead

| Measurement, observed attempts | Baseline | Optimized |
|---|---:|---:|
| CLI session wall time | 257.631 s | 254.586 s |
| Harness session measurement | 257.772 s | 254.778 s |
| Independent grading | 12.550 s | 12.792 s |
| Compression work | 0.000000 s | 0.273313 s |
| Wrapper delivery overhead | 0.000093 s | 0.275393 s |

CLI wall time includes process startup, network/model latency and all integration effects. Harness time also includes response parsing/auditing; independent grading is separate. Compressor/delivery timers exclude the wrapped command, module imports, tokenizer startup and telemetry serialization. CPU and sampled process-tree RSS are retained in JSON; sampling can double-count shared memory/miss short-lived children and measures no provider GPU resources.

## Failures, regressions and warnings

No failed recorded task, missing required usage or failed activation was observed. This does not establish zero failure risk.
- Token increase: phase3-compile-names trial 2, 72,350 → 84,227 (16.42% more). Both conditions valid=True.
- Token increase: phase3-byte-ranges trial 2, 61,850 → 80,070 (29.46% more). Both conditions valid=True.

Known temporary CODEX_HOME helper-alias warnings: 24. Unexpected stderr lines: 0. Sessions with observed billing/retry warning markers: 0.
Warning hashes/classification are in [warnings.json](warnings.json); full stderr stays private. The helper warning is explicitly allowed by the frozen protocol; actual relative launchers do not use those aliases. No harness retry, automatic resumption, replacement model, API-key fallback, purchase or top-up is authorized. Hidden provider retries are not auditable.

## Uncertainty and limitations

2000 percentile task-cluster bootstrap draws, seed 613; each cluster retains repeats/arms. Only six constructed tasks, two trials each; not a representative field sample. Offline intervals are null.

Task-cluster 95% intervals: `{"provider_total_savings": [-0.028910267584764338, 0.17090259651050965], "mean_latency_delta_seconds": [-1.5671234249166446, 1.103471041583968], "success_rate_delta": [0.0, 0.0]}`. Provider savings intervals use fractions, so multiply by 100 for percentage points. Intervals are unavailable if the campaign or required usage is incomplete. The two repeats/conditions stay together when resampling each task cluster; trials are not treated as independent tasks.

The four remaining pilot tasks were exposed during preparation; the two new tasks were held out from prior agent evaluations and safeguard tuning, then exposed by this protocol. All six are constructed disposable workloads, not an external field sample. Sampling precision/generalization remains limited. Cache warming, service/model variability, order and different agent actions can affect aggregate usage and latency. The primary result is descriptive paired usage, not an isolated causal effect of compression alone.

Only controlled explicit-wrapper effectiveness is measured. Automatic-hook discovery and voluntary skill adoption are not evaluated. The requested model is gpt-6.1-terra at medium reasoning with the pinned CLI; provider usage does not independently attest the served model when no model identifier is emitted.

Authentication used existing ChatGPT Plus. Allowance or existing credits may be consumed. No invoice/balance/billing statement was obtained, so actual monetary cost and actual money saved remain unknown. No API-equivalent cost calculation is included. Token reductions must not be presented as subscription cash savings.

## Evidence, reproducibility and scope

Approved plan SHA-256: `346d0f5e5ba627f1757cb536dfa06f5a6ecab9a7a2a3bc5e398db1e4f3669b39`. The exporter verified 146 snapshotted files unchanged, including historical results and validated source. No compression algorithm, frozen task, prompt, schedule or generation condition was changed during execution.

[results.json](results.json), [summary.json](summary.json), [pilot-summary.json](pilot-summary.json), [provider-usage.json](provider-usage.json), [plan.json](plan.json), [execution-ledger.json](execution-ledger.json), [per-session.csv](per-session.csv), [per-pair.csv](per-pair.csv) and [per-output.csv](per-output.csv) preserve numeric results. [planned-slots.json](planned-slots.json) retains every unstarted/partial slot. The unmodified generic [harness report](harness-report.md) is retained as execution evidence; this report records actual approval/execution status.

Complete selected non-reasoning events, stderr, synthetic repairs/diffs, grading logs and original diagnostic bytes are retained under ignored `benchmark-results/phase3-v1/live/private-evidence/`. Original footer paths were valid during the agent sessions; after disposable clone cleanup use the preserved backup mappings. Public exports contain only synthetic task definitions, statuses, measurements and hashes; no credentials, private user prompts or sensitive logs are exported. The exporter `benchmarks/phase3-v1/summarize-live.py` starts no agents and refuses overwrites.

An initial offline export failed the environment check because its src-path override exposed source egg-info metadata instead of the installed distribution metadata used by the approved CLI. The override was removed. [reporting-notes.json](reporting-notes.json) preserves the reporting failure; the approved implementation, live data and session count were unchanged.

No session beyond the approved schedule is authorized or started. No push, publication, release or issue closure was performed. Preserve all negative and incomplete results; further runs or public README claims require a separate review/approval.
