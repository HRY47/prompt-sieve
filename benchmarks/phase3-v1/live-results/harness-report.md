# Phase3-v1 paired coding benchmark

**actual fresh Codex sessions; no billing audit.**

Plan SHA-256: `346d0f5e5ba627f1757cb536dfa06f5a6ecab9a7a2a3bc5e398db1e4f3669b39`. Actual live sessions started: 24.

Local diagnostic counter: `tiktoken:o200k_base`. Target-model tokenizer mapping is unverified. Heuristic offline counts are estimates, not model tokens.

| Task | Recorded B / O | Checks passed B / O | Activation failures B / O | Actual total tokens B / O | Local delivered diagnostic tokens B / O |
|---|---:|---:|---:|---:|---:|
| phase3-byte-ranges | 2 / 2 | 2 / 2 | 0 / 0 | 120140 / 133298 | 9964 / 1069 |
| phase3-compile-names | 2 / 2 | 2 / 2 | 0 / 0 | 130235 / 139673 | 8040 / 3332 |
| pilot-dag-scheduler | 2 / 2 | 2 / 2 | 0 / 0 | 143488 / 104578 | 9468 / 1054 |
| pilot-shell-quoting | 2 / 2 | 2 / 2 | 0 / 0 | 117444 / 104187 | 1110 / 1106 |
| pilot-sqlite-batch | 2 / 2 | 2 / 2 | 0 / 0 | 117576 / 105055 | 9970 / 1080 |
| pilot-stream-lines | 2 / 2 | 2 / 2 | 0 / 0 | 115946 / 104503 | 9952 / 1062 |

Actual total = provider-reported input + output. Cached input and reasoning are not added again. Null/None means unavailable, never zero. Offline reference repairs are not model trials.

Complete pairs: 12/12; both successful: 12; regressions: 0; token-increase pairs: 2.

All-scheduled provider-total savings fraction: `0.07187555801398715`. Both-successful-pairs fraction: `0.07187555801398715`. Successful optimizations: 10.

Failed attempts and incomplete pairs remain in JSON/CSV. All-scheduled usage/savings remain null if any required usage/condition is missing. Observed-complete-pair figures are separate coverage-limited descriptions; failed tasks do not count as successful optimizations.

| Condition | Measured runtime s | Compressor s | Wrapper overhead s | Eligible / verified compressed outputs |
|---|---:|---:|---:|---:|
| baseline | 257.772 | 0.000000 | 0.000093 | 18 / 0 |
| optimized | 254.778 | 0.273313 | 0.275393 | 18 / 18 |

Runtime includes process startup, diagnostic delivery and instrumentation; independent verification time/resources remain separate in JSON. Compressor timers exclude the command, tokenizer initialization and telemetry serialization. Local diagnostic counts include footers but omit repeated request context; they are never substituted for provider usage.

## Negative and missing results

Stop reason: `None`.
No negative result in this replay. Failure/missing-evidence paths are exercised separately in automated tests and the negative-case report.

## Uncertainty and limitations

2000 percentile task-cluster bootstrap draws, seed 613; each cluster retains repeats/arms. Only six constructed tasks, two trials each; not a representative field sample. Offline intervals are null.

Task-cluster intervals: `{"provider_total_savings": [-0.028910267584764338, 0.17090259651050965], "mean_latency_delta_seconds": [-1.5671234249166446, 1.103471041583968], "success_rate_delta": [0.0, 0.0]}`.

The four pilot tasks are exposed but not previously model-evaluated; two tasks were newly authored before compression replay and were not used to tune safeguards. They are now exposed evaluation fixtures, not an external blind field sample. Separate origin summaries are retained in JSON.

Short-output control success means exact unchanged delivery, not missing activation. Long-output activation requires verified compression; fallback, absent telemetry and eligible bypasses remain failures. No hook/skill adoption is measured. Cache/order/model/service variability and differing agent trajectories remain confounders.

Subscription usage may consume allowance/existing credits. Actual billing, actual money saved and API-equivalent cost estimates are unavailable. No dollar savings are claimed. Do not add offline savings or oracle pass rates to the README as real-agent evidence.

No live execution or expansion is authorized by this report. A new explicit approval of the phase3-v1 plan is required.
