# PromptSieve paired coding workload benchmark

**Deterministic synthetic fixture validation; no coding-agent evaluation.**

Corpus SHA-256: `ee741c382c54fdd69d5ffef4786c747d0e6064e24170c7a9835ad0d4320fded6`  
Plan SHA-256: `a7baed351b309fa00185ad116a63a384316141ad243b026aa5bfccc8b2c9ffd5`  
Implementation SHA-256: `310d7108f186c384a2e69b9aaaddc18a2b7c819f16f4b71fa4dd8e7cc5aa6690`

Tokenizer: `tiktoken:o200k_base` (text_tokenizer); target model mapping is unverified. These are local text counts, not billed tokens. Null provider fields mean unavailable, never zero.

| Integration | Paired runs | Baseline checks | Optimized checks | Text reduction | Request proxy reduction | Regressions | Eligible changed | Host-visible verified |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| codex-wrapper | 5 | 5/5 | 5/5 | 82.3% | 74.7% | 0 | 100.0% | 0 |

Fixture checks use predefined reference repairs after diagnostic preservation checks. Their success rate measures the harness, not agent ability. The skill arm counts full skill text and tests its wrapper transport; autonomous skill discovery and use require an actual agent run.

## Usage, cost and latency

| Integration | Baseline reported input/output | Optimized reported input/output | Baseline mean s | Optimized mean s | Optimized compressor pipeline s | API cost per success B / O |
|---|---:|---:|---:|---:|---:|---:|
| codex-wrapper | unavailable | unavailable | 2.765 | 2.780 | 0.093 | unavailable / unavailable |

Compressor pipeline overhead includes storage/footer handling and excludes the wrapped command; total execution includes instrumentation, tokenizer loading and oracle repair in fixture mode. Independent verification time is recorded separately. Resource samples and per-category reported reasoning/cache tokens are in JSON/CSV.

API list-price estimates are not invoices or money saved. Subscription runs report usage reductions only. Missing categories, cache TTLs, or auxiliary model prices leave costs unavailable. Reasoning tokens are included in output and never charged twice.

Pricing assumptions: `null`

## Uncertainty

95% percentile bootstrap intervals resample tasks with all repeats and paired arms together (2,000 samples, seed 47). Fixture intervals describe variation across this constructed suite; they do not estimate agent stochasticity or real-world generalization. Repeated fixture runs measure local timing variation. Small samples and all-pass fixtures cannot establish zero failure risk.

- codex-wrapper: text savings CI `[0.7011093502377179, 0.857994664992939]`; mean optimized-minus-baseline latency CI (seconds) `[-0.03641120539996336, 0.04859684680050123]`; success-rate delta CI `[0.0, 0.0]`; provider-input savings CI `None`.

## Per-task pairs

| Task | Integration | Repeat | Checks B / O | Visible text tokens B / O | Wall seconds B / O | Regression |
|---|---|---:|---|---:|---:|---|
| pilot-dag-scheduler | codex-wrapper | 0 | True / True | 2448 / 358 | 2.623 / 2.661 | False |
| pilot-junit-summary | codex-wrapper | 0 | True / True | 2633 / 424 | 2.798 / 2.820 | False |
| pilot-shell-quoting | codex-wrapper | 0 | True / True | 366 / 365 | 2.784 / 2.821 | False |
| pilot-sqlite-batch | codex-wrapper | 0 | True / True | 2579 / 367 | 2.762 / 2.682 | False |
| pilot-stream-lines | codex-wrapper | 0 | True / True | 2570 / 359 | 2.856 / 2.917 | False |

## Skips and fallback

- codex-wrapper: optimized skip reasons `{"below_min_chars": 1}`. Safeguard/no-gain/storage-fallback cases: 0. Production integrations do not expose finer skip reasons.

## Limitations

- New coding tasks with real pytest diagnostics; five-task pilot is not a representative field sample.
- Fixture repairs use an oracle; their pass rate is not coding-agent accuracy.
- Text token counts and single-exposure request proxies are not provider usage.
- Instructions, loaded skill text, metadata and footers are counted locally; host framing, repeated context and hidden prompts remain unknown.
- RSS samples sum processes, can double-count shared pages and miss short-lived children; GPU memory is unavailable.
- List-price costs are estimates, including on subscriptions; no actual billing savings are claimed.
- Agent environment isolation is attested by the operator; CLI sandboxes do not isolate global credentials/settings.

## README recommendation

Credible now: describe the reproducible 5-task harness and local production-wrapper/hook contract checks. Do not advertise these fixture percentages as real-world token, task-success, latency, subscription or dollar savings. Publish agent savings only after repeated paired runs with provider usage, independent successes, model-visible evidence, pinned settings and stated uncertainty; disclose all regressions.
