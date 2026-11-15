# PromptSieve paired coding workload benchmark

**Opt-in coding-agent evaluation on synthetic held-out workloads.**

Corpus SHA-256: `695f36574a168447cbdd8f683681f8829506a22707475e63f74e5421eb52483d`  
Plan SHA-256: `11cfd1eb92b812994fe477ceb9d0d9dc4f2b19ab613d617bb2a513d6edead4b6`  
Implementation SHA-256: `5b07e93a13e93767c7fab465cda62536c77e33bc629d8e5989774e97bdea753b`

Tokenizer: `tiktoken:o200k_base` (text_tokenizer); target model mapping is unverified. These are local text counts, not billed tokens. Null provider fields mean unavailable, never zero.

| Integration | Paired runs | Baseline checks | Optimized checks | Text reduction | Request proxy reduction | Regressions | Eligible changed | Host-visible verified |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| codex-wrapper | 1 | 1/1 | 1/1 | 82.6% | unavailable | 0 | 100.0% | 2 |

Success requires the independent checker, immutable workload files, a successful CLI exit, and no recorded agent failure. Costs of retries and failures are retained.

## Usage, cost and latency

| Integration | Baseline reported input/output | Optimized reported input/output | Baseline mean s | Optimized mean s | Optimized compressor pipeline s | API cost per success B / O |
|---|---:|---:|---:|---:|---:|---:|
| codex-wrapper | 58269 / 686 | 52993 / 648 | 24.343 | 22.685 | 0.031 | unavailable / unavailable |

Compressor pipeline overhead includes storage/footer handling and excludes the wrapped command; total execution includes instrumentation, tokenizer loading and oracle repair in fixture mode. Independent verification time is recorded separately. Resource samples and per-category reported reasoning/cache tokens are in JSON/CSV.

API list-price estimates are not invoices or money saved. Subscription runs report usage reductions only. Missing categories, cache TTLs, or auxiliary model prices leave costs unavailable. Reasoning tokens are included in output and never charged twice.

Pricing assumptions: `null`

## Uncertainty

95% percentile bootstrap intervals resample tasks with all repeats and paired arms together (2,000 samples, seed 47). Fixture intervals describe variation across this constructed suite; they do not estimate agent stochasticity or real-world generalization. Repeated fixture runs measure local timing variation. Small samples and all-pass fixtures cannot establish zero failure risk.

- codex-wrapper: text savings CI `None`; mean optimized-minus-baseline latency CI (seconds) `None`; success-rate delta CI `None`; provider-input savings CI `None`.

## Per-task pairs

| Task | Integration | Repeat | Checks B / O | Visible text tokens B / O | Wall seconds B / O | Regression |
|---|---|---:|---|---:|---:|---|
| pilot-junit-summary | codex-wrapper | 0 | True / True | 5184 / 901 | 24.343 / 22.685 | False |

## Skips and fallback

- codex-wrapper: optimized skip reasons `{"below_min_chars": 4}`. Safeguard/no-gain/storage-fallback cases: 0. Production integrations do not expose finer skip reasons.

## Limitations

- New coding tasks with real pytest diagnostics; five-task pilot is not a representative field sample.
- Fixture repairs use an oracle; their pass rate is not coding-agent accuracy.
- Text token counts and single-exposure request proxies are not provider usage.
- Instructions, loaded skill text, metadata and footers are counted locally; host framing, repeated context and hidden prompts remain unknown.
- RSS samples sum processes, can double-count shared pages and miss short-lived children; GPU memory is unavailable.
- List-price costs are estimates, including on subscriptions; no actual billing savings are claimed.
- Agent environment isolation is attested by the operator; CLI sandboxes do not isolate global credentials/settings.

## README recommendation

Credible now: describe the reproducible 1-task harness and local production-wrapper/hook contract checks. Do not advertise these fixture percentages as real-world token, task-success, latency, subscription or dollar savings. Publish agent savings only after repeated paired runs with provider usage, independent successes, model-visible evidence, pinned settings and stated uncertainty; disclose all regressions.
