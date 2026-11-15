# PromptSieve paired coding workload benchmark

**Deterministic synthetic fixture validation; no coding-agent evaluation.**

Corpus SHA-256: `7ee1ad7faa75e0f8b2e5c6337ef8c11f178cbc7d30d1c28cb316b1eac5d753a7`  
Plan SHA-256: `66989b02f19b2214a2337edb8a3b394ec59084c6ec5177c6866b9f00ead0915d`  
Implementation SHA-256: `c8bffd707684ef071e9e474a5a01e9755aea466bb6953a25a912ab6b5ccb8507`

Tokenizer: `tiktoken:o200k_base` (text_tokenizer); target model mapping is unverified. These are local text counts, not billed tokens. Null provider fields mean unavailable, never zero.

| Integration | Paired runs | Baseline checks | Optimized checks | Text reduction | Request proxy reduction | Regressions | Eligible changed | Host-visible verified |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| claude-hook | 72 | 72/72 | 72/72 | 86.1% | 83.9% | 0 | 100.0% | 0 |
| codex-skill | 72 | 72/72 | 72/72 | 86.0% | 63.0% | 0 | 100.0% | 0 |
| codex-wrapper | 72 | 72/72 | 72/72 | 86.0% | 82.4% | 0 | 100.0% | 0 |

Fixture checks use predefined reference repairs after diagnostic preservation checks. Their success rate measures the harness, not agent ability. The skill arm counts full skill text and tests its wrapper transport; autonomous skill discovery and use require an actual agent run.

## Usage, cost and latency

| Integration | Baseline reported input/output | Optimized reported input/output | Baseline mean s | Optimized mean s | Optimized compressor pipeline s | API cost per success B / O |
|---|---:|---:|---:|---:|---:|---:|
| claude-hook | unavailable | unavailable | 0.069 | 0.081 | 0.888 | unavailable / unavailable |
| codex-skill | unavailable | unavailable | 1.017 | 1.022 | 1.288 | unavailable / unavailable |
| codex-wrapper | unavailable | unavailable | 1.019 | 1.033 | 1.295 | unavailable / unavailable |

Compressor pipeline overhead includes storage/footer handling and excludes the wrapped command; total execution includes instrumentation, tokenizer loading and oracle repair in fixture mode. Independent verification time is recorded separately. Resource samples and per-category reported reasoning/cache tokens are in JSON/CSV.

API list-price estimates are not invoices or money saved. Subscription runs report usage reductions only. Missing categories, cache TTLs, or auxiliary model prices leave costs unavailable. Reasoning tokens are included in output and never charged twice.

Pricing assumptions: `null`

## Uncertainty

95% percentile bootstrap intervals resample tasks with all repeats and paired arms together (2,000 samples, seed 47). Fixture intervals describe variation across this constructed suite; they do not estimate agent stochasticity or real-world generalization. Repeated fixture runs measure local timing variation. Small samples and all-pass fixtures cannot establish zero failure risk.

- claude-hook: text savings CI `[0.7339191102418519, 0.9465468306527909]`; mean optimized-minus-baseline latency CI (seconds) `[0.008912116111089417, 0.014529188374972869]`; success-rate delta CI `[0.0, 0.0]`; provider-input savings CI `None`.
- codex-skill: text savings CI `[0.7332451887762597, 0.945717470289362]`; mean optimized-minus-baseline latency CI (seconds) `[-0.006192951180550053, 0.015979548138811122]`; success-rate delta CI `[0.0, 0.0]`; provider-input savings CI `None`.
- codex-wrapper: text savings CI `[0.7332749476962, 0.9457078200618579]`; mean optimized-minus-baseline latency CI (seconds) `[0.005923571805551673, 0.022742265500006117]`; success-rate delta CI `[0.0, 0.0]`; provider-input savings CI `None`.

## Per-task pairs

| Task | Integration | Repeat | Checks B / O | Visible text tokens B / O | Wall seconds B / O | Regression |
|---|---|---:|---|---:|---:|---|
| binary-search | claude-hook | 0 | True / True | 3323 / 161 | 0.075 / 0.087 | False |
| binary-search | claude-hook | 1 | True / True | 3323 / 160 | 0.070 / 0.089 | False |
| binary-search | claude-hook | 2 | True / True | 3323 / 161 | 0.081 / 0.092 | False |
| bounds-inclusive | claude-hook | 0 | True / True | 3324 / 163 | 0.068 / 0.085 | False |
| bounds-inclusive | claude-hook | 1 | True / True | 3324 / 163 | 0.071 / 0.090 | False |
| bounds-inclusive | claude-hook | 2 | True / True | 3324 / 164 | 0.072 / 0.088 | False |
| c-missing-header | claude-hook | 0 | True / True | 3104 / 3104 | 0.056 / 0.056 | False |
| c-missing-header | claude-hook | 1 | True / True | 3104 / 3104 | 0.063 / 0.056 | False |
| c-missing-header | claude-hook | 2 | True / True | 3104 / 3104 | 0.057 / 0.056 | False |
| csv-quotes | claude-hook | 0 | True / True | 3332 / 170 | 0.068 / 0.088 | False |
| csv-quotes | claude-hook | 1 | True / True | 3332 / 169 | 0.080 / 0.100 | False |
| csv-quotes | claude-hook | 2 | True / True | 3332 / 169 | 0.072 / 0.088 | False |
| dedupe-order | claude-hook | 0 | True / True | 3326 / 162 | 0.073 / 0.092 | False |
| dedupe-order | claude-hook | 1 | True / True | 3326 / 164 | 0.072 / 0.086 | False |
| dedupe-order | claude-hook | 2 | True / True | 3326 / 162 | 0.073 / 0.085 | False |
| dependency-conflict | claude-hook | 0 | True / True | 2900 / 119 | 0.060 / 0.076 | False |
| dependency-conflict | claude-hook | 1 | True / True | 2900 / 117 | 0.060 / 0.082 | False |
| dependency-conflict | claude-hook | 2 | True / True | 2900 / 117 | 0.055 / 0.071 | False |
| exception-cause | claude-hook | 0 | True / True | 3439 / 276 | 0.072 / 0.090 | False |
| exception-cause | claude-hook | 1 | True / True | 3439 / 276 | 0.076 / 0.085 | False |
| exception-cause | claude-hook | 2 | True / True | 3439 / 276 | 0.076 / 0.095 | False |
| falsey-default | claude-hook | 0 | True / True | 3321 / 158 | 0.070 / 0.091 | False |
| falsey-default | claude-hook | 1 | True / True | 3321 / 157 | 0.072 / 0.090 | False |
| falsey-default | claude-hook | 2 | True / True | 3321 / 160 | 0.075 / 0.094 | False |
| generator-total | claude-hook | 0 | True / True | 3318 / 155 | 0.070 / 0.089 | False |
| generator-total | claude-hook | 1 | True / True | 3318 / 156 | 0.071 / 0.092 | False |
| generator-total | claude-hook | 2 | True / True | 3318 / 157 | 0.071 / 0.088 | False |
| json-bool | claude-hook | 0 | True / True | 3476 / 315 | 0.077 / 0.091 | False |
| json-bool | claude-hook | 1 | True / True | 3476 / 314 | 0.078 / 0.091 | False |
| json-bool | claude-hook | 2 | True / True | 3476 / 314 | 0.074 / 0.087 | False |
| median-even | claude-hook | 0 | True / True | 3319 / 157 | 0.072 / 0.093 | False |
| median-even | claude-hook | 1 | True / True | 3319 / 156 | 0.078 / 0.088 | False |
| median-even | claude-hook | 2 | True / True | 3319 / 156 | 0.071 / 0.082 | False |
| mutable-state | claude-hook | 0 | True / True | 3330 / 166 | 0.071 / 0.093 | False |
| mutable-state | claude-hook | 1 | True / True | 3330 / 167 | 0.072 / 0.090 | False |
| mutable-state | claude-hook | 2 | True / True | 3330 / 166 | 0.077 / 0.093 | False |
| negative-ceiling | claude-hook | 0 | True / True | 3317 / 155 | 0.078 / 0.090 | False |
| negative-ceiling | claude-hook | 1 | True / True | 3317 / 152 | 0.071 / 0.088 | False |
| negative-ceiling | claude-hook | 2 | True / True | 3317 / 155 | 0.075 / 0.087 | False |
| path-extension | claude-hook | 0 | True / True | 3318 / 155 | 0.075 / 0.084 | False |
| path-extension | claude-hook | 1 | True / True | 3318 / 155 | 0.076 / 0.090 | False |
| path-extension | claude-hook | 2 | True / True | 3318 / 156 | 0.076 / 0.094 | False |
| rust-borrow | claude-hook | 0 | True / True | 2662 / 2662 | 0.043 / 0.046 | False |
| rust-borrow | claude-hook | 1 | True / True | 2662 / 2662 | 0.048 / 0.049 | False |
| rust-borrow | claude-hook | 2 | True / True | 2662 / 2662 | 0.047 / 0.047 | False |
| short-config | claude-hook | 0 | True / True | 75 / 74 | 0.060 / 0.060 | False |
| short-config | claude-hook | 1 | True / True | 75 / 74 | 0.076 / 0.073 | False |
| short-config | claude-hook | 2 | True / True | 75 / 74 | 0.068 / 0.067 | False |
| short-multiply | claude-hook | 0 | True / True | 77 / 76 | 0.063 / 0.062 | False |
| short-multiply | claude-hook | 1 | True / True | 77 / 76 | 0.064 / 0.066 | False |
| short-multiply | claude-hook | 2 | True / True | 77 / 76 | 0.069 / 0.069 | False |
| short-source | claude-hook | 0 | True / True | 93 / 92 | 0.058 / 0.062 | False |
| short-source | claude-hook | 1 | True / True | 93 / 92 | 0.060 / 0.063 | False |
| short-source | claude-hook | 2 | True / True | 93 / 92 | 0.061 / 0.063 | False |
| short-strip | claude-hook | 0 | True / True | 77 / 76 | 0.064 / 0.062 | False |
| short-strip | claude-hook | 1 | True / True | 77 / 76 | 0.064 / 0.070 | False |
| short-strip | claude-hook | 2 | True / True | 77 / 76 | 0.063 / 0.064 | False |
| syntax-bracket | claude-hook | 0 | True / True | 3346 / 182 | 0.081 / 0.088 | False |
| syntax-bracket | claude-hook | 1 | True / True | 3346 / 182 | 0.070 / 0.088 | False |
| syntax-bracket | claude-hook | 2 | True / True | 3346 / 181 | 0.072 / 0.084 | False |
| timezone-utc | claude-hook | 0 | True / True | 3331 / 168 | 0.067 / 0.086 | False |
| timezone-utc | claude-hook | 1 | True / True | 3331 / 168 | 0.072 / 0.086 | False |
| timezone-utc | claude-hook | 2 | True / True | 3331 / 167 | 0.073 / 0.088 | False |
| typescript-null | claude-hook | 0 | True / True | 3326 / 103 | 0.049 / 0.063 | False |
| typescript-null | claude-hook | 1 | True / True | 3326 / 105 | 0.069 / 0.064 | False |
| typescript-null | claude-hook | 2 | True / True | 3326 / 103 | 0.051 / 0.061 | False |
| unicode-bytes | claude-hook | 0 | True / True | 3318 / 156 | 0.071 / 0.116 | False |
| unicode-bytes | claude-hook | 1 | True / True | 3318 / 155 | 0.069 / 0.089 | False |
| unicode-bytes | claude-hook | 2 | True / True | 3318 / 158 | 0.077 / 0.086 | False |
| version-numeric | claude-hook | 0 | True / True | 3324 / 163 | 0.075 / 0.084 | False |
| version-numeric | claude-hook | 1 | True / True | 3324 / 163 | 0.073 / 0.086 | False |
| version-numeric | claude-hook | 2 | True / True | 3324 / 162 | 0.071 / 0.086 | False |
| binary-search | codex-skill | 0 | True / True | 3323 / 162 | 0.984 / 1.095 | False |
| binary-search | codex-skill | 1 | True / True | 3323 / 162 | 0.995 / 0.976 | False |
| binary-search | codex-skill | 2 | True / True | 3323 / 164 | 1.006 / 1.004 | False |
| bounds-inclusive | codex-skill | 0 | True / True | 3324 / 164 | 0.997 / 1.052 | False |
| bounds-inclusive | codex-skill | 1 | True / True | 3324 / 163 | 1.064 / 1.063 | False |
| bounds-inclusive | codex-skill | 2 | True / True | 3324 / 164 | 1.003 / 1.006 | False |
| c-missing-header | codex-skill | 0 | True / True | 3104 / 3104 | 0.943 / 0.987 | False |
| c-missing-header | codex-skill | 1 | True / True | 3104 / 3104 | 1.031 / 0.955 | False |
| c-missing-header | codex-skill | 2 | True / True | 3104 / 3104 | 1.021 / 0.991 | False |
| csv-quotes | codex-skill | 0 | True / True | 3332 / 171 | 1.092 / 1.119 | False |
| csv-quotes | codex-skill | 1 | True / True | 3332 / 172 | 1.019 / 1.086 | False |
| csv-quotes | codex-skill | 2 | True / True | 3332 / 173 | 1.027 / 1.047 | False |
| dedupe-order | codex-skill | 0 | True / True | 3326 / 166 | 1.045 / 1.090 | False |
| dedupe-order | codex-skill | 1 | True / True | 3326 / 168 | 1.023 / 1.050 | False |
| dedupe-order | codex-skill | 2 | True / True | 3326 / 167 | 1.010 / 1.027 | False |
| dependency-conflict | codex-skill | 0 | True / True | 2900 / 122 | 1.062 / 1.049 | False |
| dependency-conflict | codex-skill | 1 | True / True | 2900 / 123 | 0.940 / 0.910 | False |
| dependency-conflict | codex-skill | 2 | True / True | 2900 / 122 | 0.953 / 0.998 | False |
| exception-cause | codex-skill | 0 | True / True | 3439 / 278 | 1.092 / 1.120 | False |
| exception-cause | codex-skill | 1 | True / True | 3439 / 278 | 1.017 / 0.994 | False |
| exception-cause | codex-skill | 2 | True / True | 3439 / 280 | 0.970 / 1.015 | False |
| falsey-default | codex-skill | 0 | True / True | 3321 / 161 | 1.006 / 1.008 | False |
| falsey-default | codex-skill | 1 | True / True | 3321 / 162 | 1.029 / 1.038 | False |
| falsey-default | codex-skill | 2 | True / True | 3321 / 160 | 1.005 / 1.024 | False |
| generator-total | codex-skill | 0 | True / True | 3318 / 158 | 1.149 / 1.036 | False |
| generator-total | codex-skill | 1 | True / True | 3318 / 157 | 1.054 / 1.040 | False |
| generator-total | codex-skill | 2 | True / True | 3318 / 157 | 0.936 / 1.032 | False |
| json-bool | codex-skill | 0 | True / True | 3476 / 317 | 1.003 / 0.988 | False |
| json-bool | codex-skill | 1 | True / True | 3476 / 317 | 1.007 / 1.033 | False |
| json-bool | codex-skill | 2 | True / True | 3476 / 317 | 0.986 / 0.955 | False |
| median-even | codex-skill | 0 | True / True | 3319 / 159 | 1.073 / 1.043 | False |
| median-even | codex-skill | 1 | True / True | 3319 / 160 | 1.127 / 1.105 | False |
| median-even | codex-skill | 2 | True / True | 3319 / 160 | 0.996 / 0.991 | False |
| mutable-state | codex-skill | 0 | True / True | 3330 / 170 | 1.062 / 1.033 | False |
| mutable-state | codex-skill | 1 | True / True | 3330 / 171 | 1.026 / 1.020 | False |
| mutable-state | codex-skill | 2 | True / True | 3330 / 170 | 0.984 / 0.928 | False |
| negative-ceiling | codex-skill | 0 | True / True | 3317 / 157 | 0.944 / 1.018 | False |
| negative-ceiling | codex-skill | 1 | True / True | 3317 / 158 | 1.064 / 1.082 | False |
| negative-ceiling | codex-skill | 2 | True / True | 3317 / 157 | 0.924 / 0.997 | False |
| path-extension | codex-skill | 0 | True / True | 3318 / 157 | 1.053 / 1.066 | False |
| path-extension | codex-skill | 1 | True / True | 3318 / 159 | 1.047 / 1.161 | False |
| path-extension | codex-skill | 2 | True / True | 3318 / 158 | 0.925 / 0.982 | False |
| rust-borrow | codex-skill | 0 | True / True | 2662 / 2662 | 0.998 / 1.033 | False |
| rust-borrow | codex-skill | 1 | True / True | 2662 / 2662 | 1.047 / 0.945 | False |
| rust-borrow | codex-skill | 2 | True / True | 2662 / 2662 | 0.959 / 0.966 | False |
| short-config | codex-skill | 0 | True / True | 74 / 73 | 0.970 / 1.025 | False |
| short-config | codex-skill | 1 | True / True | 74 / 73 | 1.016 / 1.033 | False |
| short-config | codex-skill | 2 | True / True | 74 / 73 | 0.984 / 0.997 | False |
| short-multiply | codex-skill | 0 | True / True | 76 / 75 | 1.045 / 1.043 | False |
| short-multiply | codex-skill | 1 | True / True | 76 / 75 | 1.021 / 1.079 | False |
| short-multiply | codex-skill | 2 | True / True | 76 / 75 | 1.001 / 0.909 | False |
| short-source | codex-skill | 0 | True / True | 92 / 91 | 0.989 / 0.962 | False |
| short-source | codex-skill | 1 | True / True | 92 / 91 | 1.066 / 1.053 | False |
| short-source | codex-skill | 2 | True / True | 92 / 91 | 0.993 / 1.008 | False |
| short-strip | codex-skill | 0 | True / True | 76 / 75 | 1.004 / 1.053 | False |
| short-strip | codex-skill | 1 | True / True | 76 / 75 | 1.017 / 1.060 | False |
| short-strip | codex-skill | 2 | True / True | 76 / 75 | 0.996 / 1.002 | False |
| syntax-bracket | codex-skill | 0 | True / True | 3346 / 185 | 0.939 / 0.941 | False |
| syntax-bracket | codex-skill | 1 | True / True | 3346 / 184 | 1.055 / 1.047 | False |
| syntax-bracket | codex-skill | 2 | True / True | 3346 / 185 | 0.974 / 0.923 | False |
| timezone-utc | codex-skill | 0 | True / True | 3331 / 171 | 1.061 / 0.998 | False |
| timezone-utc | codex-skill | 1 | True / True | 3331 / 172 | 1.080 / 1.129 | False |
| timezone-utc | codex-skill | 2 | True / True | 3331 / 171 | 0.997 / 1.013 | False |
| typescript-null | codex-skill | 0 | True / True | 3326 / 107 | 1.024 / 0.975 | False |
| typescript-null | codex-skill | 1 | True / True | 3326 / 107 | 1.058 / 0.968 | False |
| typescript-null | codex-skill | 2 | True / True | 3326 / 107 | 0.954 / 0.982 | False |
| unicode-bytes | codex-skill | 0 | True / True | 3318 / 158 | 0.985 / 0.977 | False |
| unicode-bytes | codex-skill | 1 | True / True | 3318 / 158 | 1.212 / 1.152 | False |
| unicode-bytes | codex-skill | 2 | True / True | 3318 / 158 | 1.115 / 1.055 | False |
| version-numeric | codex-skill | 0 | True / True | 3324 / 165 | 1.045 / 1.057 | False |
| version-numeric | codex-skill | 1 | True / True | 3324 / 166 | 0.988 / 1.017 | False |
| version-numeric | codex-skill | 2 | True / True | 3324 / 163 | 0.937 / 0.944 | False |
| binary-search | codex-wrapper | 0 | True / True | 3323 / 165 | 1.048 / 1.038 | False |
| binary-search | codex-wrapper | 1 | True / True | 3323 / 165 | 1.033 / 1.057 | False |
| binary-search | codex-wrapper | 2 | True / True | 3323 / 161 | 1.044 / 1.053 | False |
| bounds-inclusive | codex-wrapper | 0 | True / True | 3324 / 165 | 0.942 / 1.043 | False |
| bounds-inclusive | codex-wrapper | 1 | True / True | 3324 / 164 | 1.015 / 1.069 | False |
| bounds-inclusive | codex-wrapper | 2 | True / True | 3324 / 164 | 1.046 / 0.978 | False |
| c-missing-header | codex-wrapper | 0 | True / True | 3104 / 3104 | 0.990 / 1.030 | False |
| c-missing-header | codex-wrapper | 1 | True / True | 3104 / 3104 | 1.004 / 1.016 | False |
| c-missing-header | codex-wrapper | 2 | True / True | 3104 / 3104 | 0.921 / 0.994 | False |
| csv-quotes | codex-wrapper | 0 | True / True | 3332 / 173 | 0.954 / 1.059 | False |
| csv-quotes | codex-wrapper | 1 | True / True | 3332 / 171 | 1.036 / 1.075 | False |
| csv-quotes | codex-wrapper | 2 | True / True | 3332 / 172 | 0.993 / 1.022 | False |
| dedupe-order | codex-wrapper | 0 | True / True | 3326 / 165 | 1.032 / 1.067 | False |
| dedupe-order | codex-wrapper | 1 | True / True | 3326 / 166 | 1.002 / 0.980 | False |
| dedupe-order | codex-wrapper | 2 | True / True | 3326 / 166 | 1.032 / 1.060 | False |
| dependency-conflict | codex-wrapper | 0 | True / True | 2900 / 122 | 1.122 / 1.009 | False |
| dependency-conflict | codex-wrapper | 1 | True / True | 2900 / 121 | 0.955 / 1.053 | False |
| dependency-conflict | codex-wrapper | 2 | True / True | 2900 / 122 | 1.006 / 1.059 | False |
| exception-cause | codex-wrapper | 0 | True / True | 3439 / 278 | 1.006 / 1.002 | False |
| exception-cause | codex-wrapper | 1 | True / True | 3439 / 279 | 1.037 / 1.058 | False |
| exception-cause | codex-wrapper | 2 | True / True | 3439 / 278 | 1.034 / 1.068 | False |
| falsey-default | codex-wrapper | 0 | True / True | 3321 / 163 | 1.019 / 1.033 | False |
| falsey-default | codex-wrapper | 1 | True / True | 3321 / 162 | 1.056 / 1.057 | False |
| falsey-default | codex-wrapper | 2 | True / True | 3321 / 161 | 1.030 / 1.055 | False |
| generator-total | codex-wrapper | 0 | True / True | 3318 / 158 | 1.016 / 1.049 | False |
| generator-total | codex-wrapper | 1 | True / True | 3318 / 158 | 0.967 / 1.067 | False |
| generator-total | codex-wrapper | 2 | True / True | 3318 / 157 | 1.052 / 1.060 | False |
| json-bool | codex-wrapper | 0 | True / True | 3476 / 316 | 1.072 / 1.088 | False |
| json-bool | codex-wrapper | 1 | True / True | 3476 / 316 | 0.997 / 1.033 | False |
| json-bool | codex-wrapper | 2 | True / True | 3476 / 316 | 0.979 / 0.970 | False |
| median-even | codex-wrapper | 0 | True / True | 3319 / 160 | 1.021 / 1.041 | False |
| median-even | codex-wrapper | 1 | True / True | 3319 / 158 | 1.211 / 1.120 | False |
| median-even | codex-wrapper | 2 | True / True | 3319 / 160 | 1.035 / 1.045 | False |
| mutable-state | codex-wrapper | 0 | True / True | 3330 / 171 | 1.011 / 1.048 | False |
| mutable-state | codex-wrapper | 1 | True / True | 3330 / 172 | 1.004 / 1.015 | False |
| mutable-state | codex-wrapper | 2 | True / True | 3330 / 171 | 1.107 / 1.054 | False |
| negative-ceiling | codex-wrapper | 0 | True / True | 3317 / 156 | 1.015 / 1.034 | False |
| negative-ceiling | codex-wrapper | 1 | True / True | 3317 / 156 | 0.929 / 1.023 | False |
| negative-ceiling | codex-wrapper | 2 | True / True | 3317 / 158 | 0.983 / 0.962 | False |
| path-extension | codex-wrapper | 0 | True / True | 3318 / 158 | 1.026 / 1.056 | False |
| path-extension | codex-wrapper | 1 | True / True | 3318 / 157 | 0.984 / 1.091 | False |
| path-extension | codex-wrapper | 2 | True / True | 3318 / 160 | 1.068 / 0.982 | False |
| rust-borrow | codex-wrapper | 0 | True / True | 2662 / 2662 | 1.000 / 1.003 | False |
| rust-borrow | codex-wrapper | 1 | True / True | 2662 / 2662 | 0.971 / 0.980 | False |
| rust-borrow | codex-wrapper | 2 | True / True | 2662 / 2662 | 1.015 / 1.030 | False |
| short-config | codex-wrapper | 0 | True / True | 74 / 73 | 1.036 / 1.026 | False |
| short-config | codex-wrapper | 1 | True / True | 74 / 73 | 1.012 / 1.030 | False |
| short-config | codex-wrapper | 2 | True / True | 74 / 73 | 1.040 / 0.962 | False |
| short-multiply | codex-wrapper | 0 | True / True | 76 / 75 | 1.029 / 1.024 | False |
| short-multiply | codex-wrapper | 1 | True / True | 76 / 75 | 0.945 / 0.950 | False |
| short-multiply | codex-wrapper | 2 | True / True | 76 / 75 | 1.082 / 1.057 | False |
| short-source | codex-wrapper | 0 | True / True | 92 / 91 | 1.034 / 1.021 | False |
| short-source | codex-wrapper | 1 | True / True | 92 / 91 | 1.019 / 1.014 | False |
| short-source | codex-wrapper | 2 | True / True | 92 / 91 | 1.025 / 1.024 | False |
| short-strip | codex-wrapper | 0 | True / True | 76 / 75 | 1.024 / 1.023 | False |
| short-strip | codex-wrapper | 1 | True / True | 76 / 75 | 1.037 / 1.040 | False |
| short-strip | codex-wrapper | 2 | True / True | 76 / 75 | 0.994 / 1.050 | False |
| syntax-bracket | codex-wrapper | 0 | True / True | 3346 / 185 | 1.025 / 1.068 | False |
| syntax-bracket | codex-wrapper | 1 | True / True | 3346 / 187 | 1.041 / 1.067 | False |
| syntax-bracket | codex-wrapper | 2 | True / True | 3346 / 188 | 1.041 / 1.004 | False |
| timezone-utc | codex-wrapper | 0 | True / True | 3331 / 170 | 1.019 / 1.037 | False |
| timezone-utc | codex-wrapper | 1 | True / True | 3331 / 170 | 0.976 / 1.070 | False |
| timezone-utc | codex-wrapper | 2 | True / True | 3331 / 171 | 1.026 / 1.069 | False |
| typescript-null | codex-wrapper | 0 | True / True | 3326 / 107 | 0.990 / 1.030 | False |
| typescript-null | codex-wrapper | 1 | True / True | 3326 / 106 | 0.989 / 0.963 | False |
| typescript-null | codex-wrapper | 2 | True / True | 3326 / 107 | 1.015 / 0.987 | False |
| unicode-bytes | codex-wrapper | 0 | True / True | 3318 / 158 | 1.024 / 1.067 | False |
| unicode-bytes | codex-wrapper | 1 | True / True | 3318 / 158 | 1.018 / 1.042 | False |
| unicode-bytes | codex-wrapper | 2 | True / True | 3318 / 158 | 1.050 / 1.068 | False |
| version-numeric | codex-wrapper | 0 | True / True | 3324 / 165 | 0.984 / 0.988 | False |
| version-numeric | codex-wrapper | 1 | True / True | 3324 / 165 | 1.043 / 1.038 | False |
| version-numeric | codex-wrapper | 2 | True / True | 3324 / 164 | 1.019 / 0.993 | False |

## Skips and fallback

- claude-hook: optimized skip reasons `{"below_min_chars": 15, "not_log_like": 3}`. Safeguard/no-gain/storage-fallback cases: 0. Production integrations do not expose finer skip reasons.
- codex-skill: optimized skip reasons `{"below_min_chars": 15, "not_log_like": 3}`. Safeguard/no-gain/storage-fallback cases: 0. Production integrations do not expose finer skip reasons.
- codex-wrapper: optimized skip reasons `{"below_min_chars": 15, "not_log_like": 3}`. Safeguard/no-gain/storage-fallback cases: 0. Production integrations do not expose finer skip reasons.

## Limitations

- Synthetic tasks with generated noise; not a field workload sample.
- Fixture repairs use an oracle; their pass rate is not coding-agent accuracy.
- Text token counts and single-exposure request proxies are not provider usage.
- Instructions, loaded skill text, metadata and footers are counted locally; host framing, repeated context and hidden prompts remain unknown.
- RSS samples sum processes, can double-count shared pages and miss short-lived children; GPU memory is unavailable.
- List-price costs are estimates, including on subscriptions; no actual billing savings are claimed.
- Agent environment isolation is attested by the operator; CLI sandboxes do not isolate global credentials/settings.

## README recommendation

Credible now: describe the reproducible 24-task synthetic harness and local production-wrapper/hook contract checks. Do not advertise these fixture percentages as real-world token, task-success, latency, subscription or dollar savings. Publish agent savings only after repeated paired runs with provider usage, independent successes, model-visible evidence, pinned settings and stated uncertainty; disclose all regressions.
