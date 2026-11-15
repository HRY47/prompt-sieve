# PromptSieve — real-agent pilot results for GitHub issue #5

**Stopped after 2 of 10 approved sessions: the enabled treatment did not deliver compression.** The other eight sessions were not started. Neither completed attempt was retried. No Claude session, API-key fallback, purchase, push or release was performed.

Approved plan: `c7544af608e2db20849c9cd037144a9b3387d6d3a091abe4bcd761effe07030c`  
Frozen implementation: `310d7108f186c384a2e69b9aaaddc18a2b7c819f16f4b71fa4dd8e7cc5aa6690`  
Model: `gpt-6.1-terra`; reasoning: `medium`; Codex CLI 0.169.0; ChatGPT Plus authentication. Each attempt had a 180-second wall limit and finished normally below the limit. The observed session timestamps are in UTC in the execution ledger.

## Actual provider-reported usage, including integration overhead

| Measurement | Baseline | Enabled condition | Baseline minus enabled |
|---|---:|---:|---:|
| Input tokens | 58,025 | 58,045 | -20 |
| Output tokens | 597 | 586 | +11 |
| Cached input tokens | 51,456 | 51,456 | +0 |
| Uncached input tokens | 6,569 | 6,589 | -20 |
| Reasoning tokens (subset of output) | 27 | 23 | +4 |
| Cache-write input tokens | 0 | 0 | +0 |
| **Total input + output** | **58,622** | **58,631** | **-9** |

**Total token reduction: -0.015353%** — the enabled condition used nine more tokens. These totals come from `codex.turn.completed.usage`, not a local tokenizer. Cached input is a subset of input and reasoning is a subset of output; neither is added twice. All model-reported request/response usage is retained, including the enabled prompt instructions, tool-call arguments, tool results, metadata and system overhead. No instruction allowance was subtracted. No PromptSieve footer was emitted. Request-by-request overhead attribution is unavailable.

## What happened and why the experiment stopped

The first scheduled task was `pilot-junit-summary`. Both agents ran the initial and final test commands through `./tools/bench-tool -- ./tools/python workload.py`, read `subject.py`, and wrote identical final source. **The enabled agent never invoked `./tools/prompt-sieve`.** The recorder is intentionally pass-through in both conditions. Its two eligible outputs in the enabled run have reason `disabled`, raw/visible SHA-256 equality, and no PromptSieve footer. The CLI transcript matches those unchanged outputs. This is a delivery/compliance failure of the enabled treatment, not evidence of a compressor algorithm failure.

The enabled prompt retained the explicit instruction to start and re-test with the pass-through recorder, while separately asking for the compression wrapper on noisy diagnostics. Those competing instructions may have contributed; this is an inference from the prompt and observed commands, not a demonstrated causal effect. No prompt, task, algorithm or frozen benchmark source was changed during the experiment.

The per-attempt supervisor stopped immediately after the enabled record failed model-visible-compression validation, before session 3 could start. Provider input/output/cached metrics were present in both runs. No model-unavailability, reported retry, authentication fallback or unexpected billing notice was observed. Actual credit deductions and account billing were not measured. The built-in provider rejected retry-configuration overrides in a read-only check; the existing provider was retained, no attempt was relaunched, and the supervisor was configured to stop at the first reported retry/reconnect/terminal error. Unreported internal transport attempts are not independently audited.

## Task correctness and coverage

| Task | Baseline | Enabled condition | Regression |
|---|---|---|---|
| pilot-dag-scheduler | Not run | Not run | Not evaluated |
| pilot-stream-lines | Not run | Not run | Not evaluated |
| pilot-sqlite-batch | Not run | Not run | Not evaluated |
| pilot-junit-summary | Passed | Passed | None observed |
| pilot-shell-quoting | Not run | Not run | Not evaluated |

**Among executed attempts:** baseline 1/1 and enabled 1/1 passed the independent private checks and a trusted public-suite copy run outside the agent repository. Immutable task files passed validation. The same initial Git revision/files were used and final source SHA-256 is identical in both attempts. **Across the planned suite:** only 1/5 task pairs was evaluated; unattempted tasks are not counted as successes or failures. No accuracy regression was observed in this pair, but there are **zero validated successful compression optimizations**.

## Runtime, overhead and measured local resources

| Measurement | Baseline | Enabled condition |
|---|---:|---:|
| Agent/harness execution, seconds | 22.694276 | 22.249475 |
| Independent grading, seconds (separate) | 1.019240 | 1.013129 |
| Pass-through bookkeeping, microseconds | 21.385 | 25.182 |
| Compressor invocations | 0 | 0 |
| Actual compression overhead | Not exercised | Not exercised |
| Harness CPU, seconds | 0.992295 | 0.971634 |
| Child CPU, seconds | 3.070000 | 3.030000 |
| Peak sampled process-tree RSS, MiB | 509.902 | 509.754 |

Combined agent/harness execution was **44.943750 seconds**, plus **2.032369 seconds** of independent grading. Per-arm timers exclude Git setup, authentication copying, preflight and report generation; no full-orchestrator timing is claimed. The enabled run was about 0.445 seconds faster, but there was no compressor invocation and no repeat: this is not a PromptSieve latency improvement. The microsecond field measures pass-through bookkeeping, excluding command execution and token measurement, not a compression benchmark. RSS is sampled local process-tree memory, can double-count shared pages/miss short-lived processes, and says nothing about remote model compute or GPU memory.

## Model-visible output evidence

| Evidence | Baseline | Enabled condition |
|---|---:|---:|
| Tool-result events in Codex JSONL | 3 | 3 |
| Eligible recorder outputs | 2 | 2 |
| Explicit compression-wrapper invocations | 0 | 0 |
| Matched changed/compressed outputs | 0 | 0 |
| PromptSieve footer occurrences | 0 | 0 |

**There is no evidence that Codex received compressed output, and positive evidence that the recorded outputs were unchanged.** See [model-visible-evidence.json](live-results/model-visible-evidence.json): it includes CLI item IDs, original output hashes, matching probe hashes, invocation counts and original provider usage. Full private tool events, stderr, final source, diffs and grader logs were retained outside the public artifact directory. Reasoning items and credentials were not exported. Evidence is at the Codex CLI tool-result boundary; no raw provider HTTP payload or signed provider receipt was captured.

## Local text estimates versus actual provider usage

Local `o200k_base` tool-output counts were 5,182 versus 5,180. Both runs had raw == visible bytes within each recorder call, so the two-token between-run difference is output variation (such as pytest runtime text), not compression. The target model tokenizer mapping remains unverified. Full reconstructed-request proxies are null because not all observed tool-result framing was captured. None of these estimates replaces the provider totals above.

## Estimated API-equivalent costs, not actual billing

Using the first-party Standard short-context API table verified before launch: **$1.00/M uncached input, $0.05/M cached input, $5.00/M output**. Both sessions reported zero cache-write tokens. No unknown-write assumption was needed for these observations. The preparation example accidentally contained Fast-mode prices; this experiment uses the separately saved [Standard snapshot](api-prices.json). [Official OpenAI pricing](https://developers.openai.com/api/docs/pricing).

| Estimate | Baseline | Enabled condition |
|---|---:|---:|
| API-equivalent cost, USD | $0.0121268 | $0.0120918 |
| API-equivalent cost per passed task, USD | $0.0121268 | $0.0120918 |
| Actual billed amount / subscription credits | Unavailable | Unavailable |

The nominal difference is **$0.0000350 (0.2886%)** in favor of the enabled label. It comes from 11 fewer output tokens offset by 20 more input tokens; it is not demonstrated compression savings. This pilot used existing ChatGPT Plus authentication, not a metered API-key account. No invoice, account-credit delta, purchased-credit balance or actual money-saved evidence was collected. Prices assume Standard speed, first-party routing and short context, and exclude taxes, tools, host costs and negotiated discounts.

## Uncertainty and expansion decision

One task pair, one attempt per condition, an early stop and failed treatment delivery do not support a meaningful confidence interval or causal savings estimate. Task/arm order, cache warming, service load, dynamic pytest output and model nondeterminism remain possible confounders. The four unattempted tasks and their objective criteria remain in the approved plan; they provide no observations in this result.

**Do not expand benchmark volume yet.** First repair and locally validate the treatment instruction/command contract, without changing compression algorithms. Freeze a new protocol and request approval for a new small activation smoke test. Require an actual wrapper invocation, a matching compressed CLI tool result, required provider usage and independent success before proposing a larger repeated experiment. No follow-up model run was started. This result does not justify a README token- or money-savings claim.

## Reproducibility and artifacts

- [Original per-attempt JSON](live-results/results.json), [CSV](live-results/results.csv), [derived pilot summary](live-results/pilot-summary.json), and [five-task status CSV](live-results/per-task.csv).
- [Approved plan snapshot](live-results/plan.json), [execution ledger](live-results/execution-ledger.json), [execution controls](live-results/execution-control.json), and [unmodified harness report](live-results/harness-report.md).
- [Offline report generator](summarize-live.py) and [execution supervisor](execute-approved.py). The supervisor applies the user's immediate-stop condition after each attempt while preserving the frozen package source.
- Recompute this report offline from retained private evidence with `.venv/bin/python benchmarks/pilot-v1/summarize-live.py --output benchmarks/pilot-v1/live-results-recomputed`; output must be a fresh directory. This command invokes no model.
- Replaying model sessions is a new experiment and requires new approval. Nothing was pushed, posted to GitHub, or released.
