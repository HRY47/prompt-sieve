# Diagnostic context safeguards — follow-up evaluation

**Historical post-fix regression check, superseded by independent review.**
The broad backward-reference fallback described below caused real diagnostic
regressions and has been removed. The results are retained as measured history,
not evidence for the current compressor. See the [review report](../answer-quality-review-v2/README.md).

The original [offline observation](offline-results.json) identified two
information losses. Its bytes, all 12 prompt fixtures, and every reference
answer are unchanged. The follow-up [observation](offline-context-safeguards.json)
evaluates the same suite after production safeguards; it does not replace the
original negative evidence or the initial implementation report.

## Decisions

| Case | Decision | Reason |
|---|---|---|
| `aq1-request-binding` | Preserve context and continue compression | The diagnostic contains an explicit request identifier that also occurs on the earlier tenant-binding line. Whole-token links identify the necessary earlier line without guessing a tenant. |
| `aq1-buried-context` | Return the exact original | The diagnostic refers to a target selected earlier without identifying a specific revision. Neither a local context window nor selecting a guessed latest binding establishes which prior output is sufficient. |

The rules do not contain benchmark IDs, reference answers, tenant/revision
names, or checks of benchmark questions. They are general log-safety rules:

- Index qualified identifiers and correlation IDs in the original normalized
  log. Starting at diagnostics, retain every connected line, including
  transitive bindings and repeated or reassigned values in source order.
  Whole-token, case-sensitive matching avoids linking `op-682` to `op-6820`.
- Discover these links before noise removal, frame limiting, deduplication or
  focusing; none of these steps may remove linked context. The independent
  optimizer verification also rejects a candidate that drops a linked line.
- When a diagnostic refers to unspecified earlier context using recognized
  backward-reference wording (`earlier`, `previous`, `previously`, `above`,
  `aforementioned`, `beforehand`), retain the exact original. Normalization,
  timestamp stripping, footer generation and competing optimizer candidates
  cannot bypass that decision. The existing `max_tokens` limit still applies;
  if the exact original cannot fit, optimization raises its existing usage error.
- Record a deliberate safety fallback as `compression_status: fallback`, with
  the decision reason, but not as an optimization defect. The offline evaluator
  can pass its evidence checks when safely delivered output is unchanged.

These safeguards favor retention over a size target. Connected context may
exceed `max_lines` or `max_frames`, and generic backward-reference wording may
conservatively decline compression even when a human could resolve the context.
They do not establish complete semantic dependency detection: ordinary words,
bare numbers, unrecognized identifiers, implicit multi-line context and other
reference wording can still require information not identified by these rules.
Compression remains lossy outside the covered safeguards.

## Offline results

| Measurement | Original observation | Follow-up |
|---|---:|---:|
| Scheduled cases | 12 | 12 |
| Baseline evidence preserved | 12/12 | 12/12 |
| Optimized evidence preserved | 10/12 | 12/12 |
| Compressed cases | 7 | 6 |
| Skipped cases | 5 | 5 |
| Deliberate unchanged-output fallbacks | 0 | 1 |
| Optimization failures / missing token measurements | 0 / 0 | 0 / 0 |
| Baseline / optimized estimated text tokens, including questions | 32,855 / 2,739 | 32,855 / 7,661 |
| Actual model-answer measurements | None | None |

The increased retained token count is intentional. Both model-answer accuracies
remain null and all 24 answer slots remain unmeasured. No model, provider API,
or coding agent was run. Passing these exposed fixtures establishes regression
coverage, not unseen-prompt generalization or real LLM accuracy. A separately authored
external evaluation set and approved genuine model measurements remain necessary before broader
release claims or closing #6's empirical requirement.

Suite content SHA-256, unchanged:
`cee12dbd34e8e44fae86606cedd4c31400df6c07ac7e87a853332dff5f551934`.

Original observation file SHA-256, unchanged:
`545623b5aafc1dceaa6bc801280a688ceb26dc4c03a01308324fecb5bd9789cd`.

Follow-up artifact SHA-256 (the report's canonical integrity field):
`5129fa048ec986b0e61f415418472c38c2467c6bbdfd6ad9938da5528b37a629`.

## Regression coverage and reproduction

`tests/test_log_context.py` adds 14 cases covering distant and transitive
bindings, reassignments, exact identifier boundaries, noise removal,
deduplication, frame limits, CI/container prefixes, candidate rejection,
backward-reference fallback, exact CRLF/ANSI/whitespace retention, the integration
shrink path, token-limit enforcement, and both original quality failures.
The assertions use additional operation/account/task IDs and wording beyond
the public benchmark cases. Existing answer grading and reference expectations
were not weakened.

Latest focused run: **106 passed**, including all answer-quality, log-format,
and safety-fallback tests:

```bash
PYTHONPATH=src .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_log_context.py tests/test_logs.py tests/test_log_formats.py tests/test_safety_fallback.py tests/test_answer_quality.py
```

Repository-wide validation: **575 passed, 27 skipped**, in 147.09 seconds:

```bash
PYTHONPATH=src .venv/bin/python -m pytest -q -p no:cacheprovider
```

The full offline quality evaluation returned **0**, with no evidence failures:

```bash
PYTHONPATH=src .venv/bin/python -m promptsieve.benchmark.answer_quality offline --cases benchmarks/answer-quality-v1/cases.jsonl --output benchmark-results/answer-quality-context-safeguards-final
```

The new `results.json` was copied using exclusive creation to
`offline-context-safeguards.json`. Use a new output directory on subsequent runs.
Syntax compilation and whitespace validation passed:

```bash
PYTHONPYCACHEPREFIX=benchmark-results/pycache-context .venv/bin/python -m compileall -q src/promptsieve/strategies/logs.py src/promptsieve/optimizer.py src/promptsieve/benchmark/answer_quality.py tests/test_log_context.py
git -c core.whitespace=cr-at-eol diff --check
```
