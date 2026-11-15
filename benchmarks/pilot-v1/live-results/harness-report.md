# PromptSieve paired coding workload benchmark

**Opt-in coding-agent evaluation on synthetic held-out workloads.**

Corpus SHA-256: `ee741c382c54fdd69d5ffef4786c747d0e6064e24170c7a9835ad0d4320fded6`  
Plan SHA-256: `c7544af608e2db20849c9cd037144a9b3387d6d3a091abe4bcd761effe07030c`  
Implementation SHA-256: `310d7108f186c384a2e69b9aaaddc18a2b7c819f16f4b71fa4dd8e7cc5aa6690`

Tokenizer: `tiktoken:o200k_base` (text_tokenizer); target model mapping is unverified. These are local text counts, not billed tokens. Null provider fields mean unavailable, never zero.

| Integration | Paired runs | Baseline checks | Optimized checks | Text reduction | Request proxy reduction | Regressions | Eligible changed | Host-visible verified |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| codex-wrapper | 1 | 1/1 | 1/1 | 0.0% | unavailable | 0 | 0.0% | 0 |

Success requires the independent checker, immutable workload files, a successful CLI exit, and no recorded agent failure. Costs of retries and failures are retained.

## Usage, cost and latency

| Integration | Baseline reported input/output | Optimized reported input/output | Baseline mean s | Optimized mean s | Optimized compressor pipeline s | API cost per success B / O |
|---|---:|---:|---:|---:|---:|---:|
| codex-wrapper | 58025 / 597 | 58045 / 586 | 22.694 | 22.249 | 0.000 | 0.012 / 0.012 |

Compressor pipeline overhead includes storage/footer handling and excludes the wrapped command; total execution includes instrumentation, tokenizer loading and oracle repair in fixture mode. Independent verification time is recorded separately. Resource samples and per-category reported reasoning/cache tokens are in JSON/CSV.

API list-price estimates are not invoices or money saved. Subscription runs report usage reductions only. Missing categories, cache TTLs, or auxiliary model prices leave costs unavailable. Reasoning tokens are included in output and never charged twice.

Pricing assumptions: `{"assumptions": ["First-party standard-speed short-context API-equivalent prices, not ChatGPT subscription or credit billing.", "The preparation example used Fast-mode rates; this snapshot uses the Standard table verified before execution.", "If cache-write usage is absent, the API-equivalent estimate assumes zero separately billed writes. Actual reported cache-write usage remains null.", "If nonzero cache writes have no TTL breakdown, assume the 30-minute write rate. This is an estimate, not billing evidence.", "Reasoning is included in reported output and is never billed twice. Excludes tax, negotiated discounts, tools and host costs."], "currency": "USD", "models": {"gpt-6.1-terra": {"cache_write_12h": 2.5, "cache_write_30m": 1.25, "cache_write_ttl": "30m", "cached_input": 0.05, "input": 1.0, "missing_cache_write_is_zero": true, "output": 5.0, "service_tier": "standard", "source": "https://developers.openai.com/api/docs/pricing"}}, "retrieved_on": "2026-11-14", "schema_version": 1, "unit": "per_1000000_tokens"}`

## Uncertainty

95% percentile bootstrap intervals resample tasks with all repeats and paired arms together (2,000 samples, seed 47). Fixture intervals describe variation across this constructed suite; they do not estimate agent stochasticity or real-world generalization. Repeated fixture runs measure local timing variation. Small samples and all-pass fixtures cannot establish zero failure risk.

- codex-wrapper: text savings CI `None`; mean optimized-minus-baseline latency CI (seconds) `None`; success-rate delta CI `None`; provider-input savings CI `None`.

## Per-task pairs

| Task | Integration | Repeat | Checks B / O | Visible text tokens B / O | Wall seconds B / O | Regression |
|---|---|---:|---|---:|---:|---|
| pilot-junit-summary | codex-wrapper | 0 | True / True | 5182 / 5180 | 22.694 / 22.249 | False |

## Skips and fallback

- codex-wrapper: optimized skip reasons `{"below_min_chars": 1, "disabled": 2}`. Safeguard/no-gain/storage-fallback cases: 0. Production integrations do not expose finer skip reasons.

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
