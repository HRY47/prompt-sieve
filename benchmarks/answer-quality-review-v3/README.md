# Second independent review — logger metadata and benchmark semantics

This response separates production fixes from benchmark infrastructure. No
commit, push, release, issue closure, model request or paid evaluation occurred.
All comparisons are offline, deterministic synthetic workloads or existing
exposed fixtures. They establish neither model-answer accuracy nor broad
compression safety.

## Findings and root causes

The high-fanout regression was independently reproduced for ISO-stamped
Logback/log4j, Spring Boot, and logger-first Python logging. Ordinary dotted
logger names and thread labels were indexed as entity identities. One diagnostic
then connected all records through metadata, preventing useful compression.
Two colon-separated Python formats already compressed; they are controls, not
misreported reproductions. The review's exact input bytes/tokenizer were not
provided, so our recorded counts are representative reproductions, not a claim
to match its exact counts.

The reviewed patch also reproduced the plain-log slowdown. The first repeated
100k-line batch measured main at 7.17 seconds median and the reviewed patch at
11.37 seconds, about 1.59x slower. That batch is retained separately from the
final paired comparison. Its other candidate measurements are historical
development observations, not substitutes for testing the final source.

Production changes in `logs.py`:

- Separate recognized severity/logger/thread/process envelopes from message
  content and explicit correlation fields. Support level-first, logger-first,
  PID/thread, time-only/bracket-first and structured JSON forms. No logger name,
  package namespace, benchmark case ID or reference answer is hardcoded.
- Keep dotted names when they occur as message identities or application data.
  Preserve transitive mappings and all reassigned/repeated occurrences.
  Correlation fields in logging headers remain identities, even at high frequency.
- Do not use a global frequency cutoff. Frequency by itself cannot prove that
  an application identity is irrelevant. A common logger field is metadata
  because of its schema/position, not because its value crossed an arbitrary count.
- Classify diagnostics once per source line per apply/verify analysis and reuse
  that result in noise removal, deduplication, frame handling and focusing.
  Logging metadata containing words such as `Exception` does not make every
  informational record an error.
- Derive actual message content for traceback and command recognition while
  returning original retained lines. Known Python chains, Java frames, echoed
  commands, compiler messages and questions remain intact.
- Find diagnostic seed identities before building an index. If there are none,
  allocate no dependency graph. Store compact tuples, including a shared empty
  tuple, rather than retaining an empty set per routine record. Graph traversal
  remains linear in indexed identity occurrences; there is no global text cache.

Both apply and verify still independently derive required evidence from the
same log-body boundaries. User questions do not seed the graph. The generic
`previous`/`above` fallback remains removed. Existing #7 counter/backend failures,
original recovery, token limits, output integrity and exit-code safeguards were
not changed. Shared optimizer/runtime/counter/normalization source matches main
after CRLF normalization (`shared-dependencies.json`).

## Measurement protocol and retained evidence

`main` means the local branch at revision
`11df96b069ede33812d1c53bc048460b9fe124c1`; no remote revision was inferred.
Trusted source snapshots record main, the pre-fix reviewed patch and candidate
implementations with raw and LF-normalized hashes. Final results use
`final-source-snapshots-v2.json`.

Each timing trial uses a fresh Python process, identical generated input,
heuristic counter, warm-up, instrumentation and rotated variant order. The
timed region is `optimize(cache=False)`, including counting and verification;
imports and input generation are outside wall time. Peak process RSS includes
interpreter, imports, input construction and warm-up. No tracemalloc runs in
these comparisons. Python version, platform, every trial, input hashes,
min/median/max wall times and peak RSS are retained. Three repetitions do not
establish universal latency or statistical independence.

The first completed three-way batch covers 1k/10k/100k Logback, Spring, a Python
colon control and plain logs (`performance-comparison.json`). An additional
completed batch reproduces logger-first Python (`python-logger-performance.json`).
Adding that format did not alter earlier inputs; both workload source versions
are retained. One later measurement attempt was interrupted while additional
envelope coverage was corrected. `interrupted-measurement.json` records exit
130 and unavailable numeric measurements; incomplete console progress is not
treated as a successful trial or silently folded into medians.

The final paired main/proposed batch reruns all sizes for Logback, Spring,
logger-first Python and plain logs on the exact final source. It is not running
concurrently with the test suite. Detailed final numbers are in the tables below
and `final-paired-performance.json`. Individual timings and memory values remain
available even when a result is unfavorable; no timing threshold is a CI test.

Main retains the error but loses three distant required binding/assignment
lines in the logging workloads. The revised compressor preserves those lines;
its output can therefore be slightly larger than main's. These are exact-line
information checks, not model-answer grades.

## Corpus results, intentional skips and remaining risks

Existing corpus comparisons are exposed **regression/challenge checks**. Relative
to the reviewed patch, no additional required-line losses were observed. Relative
to main, supported request, hex, payment and numerical bindings are preserved.
The unkeyed rollback case and the unkeyed historical destination remain negative.
No fixture or reference answer was changed to make either pass.

The v1 set has five unchanged controls. The eight-case review-derived set has
one unchanged multi-service control because the existing automatic detector
does not select that workload. The detector was not broadly relaxed. Explicit
log compression recognizes more envelopes than automatic eligibility does.
Counts for compressed comparisons and unchanged controls remain separate.

When every record shares a genuine relevant request/job identity, retaining the
entire connected component is intentional. The optimizer may choose the exact
original because there is no safe saving. Likewise, unsupported formats can
pass through unchanged, and #7 failures return originals subject to existing
verified token limits. Ordinary logger metadata alone no longer causes this.

Limits remain: implicit historical facts and logger-only state bindings are not
inferred; unfamiliar schemas can over-retain; a logging-looking statement may
be ambiguous; and high-fanout application identities can legitimately retain a
large amount of output. There is no proof of semantic sufficiency for arbitrary
logs. The original remains recoverable through the existing integrations.

## Correct evaluation roles and privacy

The eight cases under the historical directory name `answer-quality-holdout-v2`
were authored alongside fixes from known review categories. They are a challenge
set, not an independent prospective holdout. Their 7/8 observation is not
generalization evidence. Fixtures, references, raw role labels and observations
remain immutable; `classification-corrections.json` supersedes the interpretation
of the legacy labels without rewriting scientific records.

Fresh evaluations default to `regression_challenge`, irrespective of directory
or suite name. The API/CLI accept explicit regression/development roles and
reject `prospective_holdout`. New reports record the role in provenance.

Private paths in the old `validation.json` commands were replaced with portable
equivalents using `scripts/check_review_sets.py`. Historical counts/timings were
not changed. Only that metadata file and its checksum entry were amended;
`metadata-amendments.json` records old/new hashes and reasons. All other frozen
JSON, JSONL and prompt text is checked against the saved pre-review hashes.
Synthetic task paths such as `/app/...` and `/srv/...` remain intentionally
unchanged because they are essential benchmark evidence, not development-machine
paths. The public artifact audit records privacy/credential checks separately.

Per-file raw and LF-normalized hashes, Git HEAD/dirty status and relative source
paths remain recorded. LF attributes protect checked-in artifacts on Windows.
Historical snapshots need not match future production code; verify a current
result against its matching source manifest rather than relabeling old results.

## Completed empty responses — schema 3

References require nonempty answers. Schema 3 distinguishes:

| Observation | Correctness | Status/type |
|---|---|---|
| Completed correct text | `true` | `answered` |
| Completed incorrect/invalid-format text | `false` | `answered`, `reference_mismatch` |
| Completed empty or whitespace-only text | `false` | `answered_empty`, `empty_completion` |
| Missing observation | `null` | `unavailable`, `missing_response` |
| Malformed non-text response | `null` | `unavailable`, `malformed_response` |
| Explicit timeout | `null` | `provider_failure`, `timeout` |
| Provider/runtime error | `null` | `provider_failure`, `provider_runtime` |
| Untyped provider error | `null` | `provider_failure`, `unspecified_provider_failure` |
| Grading exception | `null` | `evaluation_failure`, `grading_failure` |

An import `answer` string means a completed provider response. An `error` remains
unknown correctness. Optional `error_type: timeout` or `provider_runtime` supplies
the transport distinction; arbitrary error text is not parsed by a keyword rule.
Unknown types are rejected and undeclared subtypes remain explicitly unspecified.
All attempts, reasons and raw generated text stay in their scheduled trial slots.
Empty completions count in graded-answer denominators; failures and missing
responses do not become incorrect model answers. Full-schedule accuracy remains
null when any correctness is unknown; observed accuracy always reports coverage.
Multi-trial imports retain separate outcomes, provenance and reliability.

Schema-1/2 observations are not regraded. New grading requires schema-3
preparation, preventing silent changes to historical semantics. No genuine model
answers or provider usage were collected in this work.

## Reproduce and review

Run from the checkout in the existing development environment. All output paths
must be new; the checked-in artifacts are not overwritten.

```bash
PYTHONPATH=src .venv/bin/python scripts/compare_logging.py --snapshots benchmarks/answer-quality-review-v3/final-source-snapshots-v2.json --output benchmark-results/logging-performance-local.json --styles logback,spring,python-logger-first,plain --sizes 1000,10000,100000 --repeats 3
PYTHONPATH=src .venv/bin/python scripts/compare_logging.py --snapshots benchmarks/answer-quality-review-v3/final-source-snapshots-v2.json --output benchmark-results/corpus-comparison-local.json --corpus
PYTHONPATH=src .venv/bin/python scripts/check_review_sets.py benchmark
PYTHONPATH=src .venv/bin/python scripts/check_review_sets.py production
```

The exact validation commands/results are recorded in `validation.json`.
`staging-map.csv` lists each concrete path and shared-file hunk for the two
independent change sets. Existing unrelated working-tree changes are excluded.

Suggested commits, **not executed**:

```text
test(bench): add independent quality trials, reliability and provenance
fix(logs): preserve structured context without excessive retention
```

Both sets can be independently reviewed. This is not v1.0 release approval or
evidence to close #6's empirical answer-quality requirement. Real model runs
would require separate authorization and genuinely independent evaluation data.

## Final paired measurements

These are three-run medians on the exact final source. Ranges are min–max wall
time; memory is the median of per-process peak RSS, in MiB. All underlying
samples, inputs and unfavorable observations are retained.

| 100k-line workload | Main seconds (range) | Proposed seconds (range) | Main / proposed peak MiB |
|---|---:|---:|---:|
| logback | 14.44 (14.40–14.48) | 7.69 (7.63–7.73) | 84.07 / 83.73 |
| spring | 18.46 (18.14–18.48) | 8.77 (8.76–8.80) | 98.12 / 97.48 |
| python-logger-first | 13.73 (13.48–13.73) | 8.66 (7.66–8.73) | 79.86 / 79.89 |
| plain | 6.16 (6.13–6.20) | 3.28 (3.26–3.33) | 50.38 / 49.70 |

Peak memory is approximately baseline-sized, not uniformly lower. In particular,
Python peak RSS is slightly higher in these samples. Timing ranges differ across
batches; the reviewed-patch figures are not mixed into final paired medians.

| 1k-line workload | Original estimated tokens | Main | Reviewed patch | Final proposed |
|---|---:|---:|---:|---:|
| logback | 29,473 | 821 | 29,473 | 928 |
| spring | 36,473 | 1,010 | 36,473 | 1,138 |
| python-logger-first | 26,973 | 754 | 26,973 | 853 |

All four authored binding/error lines survive in the proposed logging outputs;
main omits three distant bindings. This explains the modest output-size increase
over main. The previously reported whole-log retention is resolved for these
formats. Unknown formats and genuine high-fanout application identities remain
explicit limitations, not hidden exclusions.

## Final validation

- Production/preservation focus: **96 passed**.
- Benchmark focus: **64 passed**.
- Full repository suite: **629 passed, 27 skipped**, 174.57 seconds.
- Benchmark-only HEAD overlay: **64 passed**.
- Production-only HEAD overlay: **48 passed**.
- Syntax compilation, whitespace, source manifest and historical integrity checks passed.

The full suite was rerun after the additional time-only/bracket-first and
logged-command coverage. No formatter/linter/type checker is configured. Optional
model/platform skips are not evidence of compatibility with unexecuted backends.
No Windows-native run or genuine model accuracy evaluation was performed.
