# Issue #5 — activation-v2 live results

**Both approved sessions passed.** Optimized input plus output was **5,314 tokens
lower (9.01%)**. Both eligible diagnostic outputs were verified compressed
in the real Codex command transcript, retained the required diagnostics, and had
byte-verified recoverable originals. Baseline outputs were unchanged.

## Actual usage

| Codex/provider-reported tokens | Baseline | Optimized |
|---|---:|---:|
| Input | 58,269 | 52,993 |
| Cached input (included in input) | 41,984 | 39,040 |
| Uncached input | 16,285 | 13,953 |
| Output | 686 | 648 |
| Reasoning (reported separately) | 30 | 35 |
| Cache writes | 0 | 0 |
| Total: input + output | 58,955 | 53,641 |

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
initial Git revision `4ff1df795c7016ecbbfa4c9b73a158ab5ef0ace1`. The implementation
and approved plan SHA `11cfd1eb92b812994fe477ceb9d0d9dc4f2b19ab613d617bb2a513d6edead4b6` remained unchanged. Both used fresh disposable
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
5,043 original tokens versus
606 delivered tokens, including
footers. Baseline diagnostic text totaled 5,045.
These local text counts are not validated target-model counts, whole-request
savings, or provider usage, and are not used to derive the actual reduction above.

## Runtime and overhead

| Measurement | Baseline | Optimized |
|---|---:|---:|
| CLI session wall time | 24.163 s | 22.532 s |
| Harness session measurement | 24.343 s | 22.685 s |
| Independent verification | 0.982 s | 0.949 s |
| Compression work | 0 ms | 31.287 ms |
| Measured wrapper delivery overhead | 0.007 ms | 31.465 ms |

Optimized CLI wall time was 1.630 seconds lower
(6.75%). Both were below the 180-second cap;
summed CLI time was 46.695 seconds.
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
overwrites. It verified all 81 snapshotted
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
