# Issue #6 — first review response (historical snapshot)

The [second review response](../answer-quality-review-v3/README.md) supersedes
production and grading claims below. In particular, the eight-case set is a
review-derived challenge set, not an independent holdout. Archived JSON labels
are retained with an explicit classification correction; no observation changed.
Private invocation paths in validation metadata were replaced with portable
equivalents, with amendment hashes recorded in the second review.


The Claude Code review was investigated using representative reproductions,
the saved pre-review working tree, and isolated change-set tests. No model/API,
live coding agent, package download, commit, push, release or issue mutation ran.
The original v1 fixtures, reference answers and both historical observations are
byte-identical; `historical-files.json` and integrity tests protect them.

## Findings reproduced

| Finding | Investigation and disposition |
|---|---|
| Rust `due to 1 previous error` disables compression | Reproduced; removed generic keyword fallback |
| Python `During handling of the above exception` disables compression | Reproduced with a captured Python exception chain; both exceptions, frames and separator now survive compression |
| User question `What caused the error above?` disables compression | Reproduced; removed keyword fallback and kept user prose outside the dependency graph |
| `apply()` and `verify()` disagree about question-seeded identifiers | Reproduced; both now derive links exclusively from the same normalized log body |
| Underscore, hexadecimal, payment and numerical IDs lose context | Reproduced for all four forms; positive/negative regression coverage added |
| Linked lines keep excessive neighborhoods | Confirmed; linked context keeps the linked lines, while actual diagnostics retain their configured windows |
| Timeouts counted as wrong model answers | Reproduced by synthetic timeout injection against the saved old importer: `False/failed` became `null/provider_failure` |
| Many cases are unchanged controls | Confirmed; schema 2 reports controls separately from compressed comparisons |
| Only one measurement per condition | Confirmed; added separate trial observations, provenance and reliability |
| Implementation digest not reproducible from a patch alone | Missing provenance confirmed, but the latest historical digest itself was reproduced exactly from the saved working tree; fixed future provenance rather than rewriting old evidence |

Claude's exact reproduction inputs and tokenizer were not supplied. The table
below is a new, fully recorded representative reproduction, not a claim to
reproduce Claude's exact token counts. Rust tools were not installed locally:
the Rust case is synthetic compiler-format text, not an executed Rust build.
The Python chained traceback was captured from a real local Python exception.
All counts are dependency-free heuristic **text-token estimates**, not provider usage.

| Reproduction | Input | Pre-review delivered | Revised delivered |
|---|---:|---:|---:|
| Rust compiler wording | 1,425 | 1,425 | 66 |
| Python exception chain | 5,791 | 5,791 | 213 |
| Question containing “error above” | 5,737 | 5,737 | 251 |
| Question incorrectly seeding context links | 5,741 | 5,741 | 253 |

Inputs are in `tests/fixtures/log-context-review.jsonl`; observations are
`reproduced-before.json`, `reproduced-after.json`, and
`identifier-reproductions.json`. No reference answer or production rule contains
the benchmark's tenant names, rollback target or case IDs.

## Production decisions and limits

The generic backward-reference rule and optimizer-wide veto were removed.
Words such as `previous`, `above` and `earlier` do not independently establish
a dependency or justify whole-input fallback. Existing #7 backend-failure,
verification, token-limit, original-recovery and command-exit safeguards remain.
`optimizer.py` has no semantic diff from HEAD after withdrawing that veto.

Context identifiers now include qualified names, sufficiently distinctive
prefixed alphanumeric IDs (including the reproduced request/payment forms),
long hexadecimal IDs, and explicitly labeled numerical IDs. Numeric namespaces
distinguish `job 482` from `request 482`, ordinary counts and retry counters.
Common words, ordinary snake-case names and bare numbers do not seed links.
All connected bindings, transitive mappings and reassigned occurrences remain
in order. Discovery precedes every lossy step, and verification recomputes the
same body-only dependency graph. Prefix processing supports stacked service and
timestamp prefixes with a bounded number of stripping steps.

This is not semantic inference. Unkeyed historical facts, opaque IDs without a
recognizable form, bare numerical identities, all-letter snake-case tokens,
unfamiliar labeling conventions and implicit multi-line dependencies can still
be missed. Numeric labels themselves can be ambiguous in natural-language logs.
No new broad keyword fallback replaces the old one. Callers that require those
unsupported dependencies must use the original output; the lossy log candidate
is not a guarantee of task-level sufficiency. Privately saved originals remain
recoverable through the existing integrations.

The v1 request-to-tenant mapping now survives compression. `aq1-buried-context`
is again an explicit **negative case**: its rollback target is omitted. This
is more honest than passing the fixture by disabling ordinary log compression.
The prior all-pass observation remains historical and is labeled superseded,
not presented as independent validation of current rules.

### Large logs

`performance-100k.json` records two 100,001-line probes with Python allocation
tracing enabled. Sparse links produced 22 output lines in 11.04 seconds with
31,994,312 peak traced bytes. A shared job ID on every line retained all 100,001
lines unchanged in 7.77 seconds with 49,572,382 peak traced bytes. The smaller
1k/10k/50k probes are also retained. These are local observations with tracing
overhead, not latency guarantees or full-process RSS; pre-created input and
native allocations are excluded from the reported traced-memory peak.

Graph traversal is linear in indexed identifier occurrences and lines; it does
not repeatedly rescan the log for each discovered ID. Worst-case retention is
the whole input. We deliberately do not cap a connected component by dropping
its evidence to satisfy a savings target. High-fanout tests check this behavior.

## Benchmark methodology, trials and reliability

Schema 2 originally classified completed empty answers as unavailable. Schema 3
corrects them to attempted incorrect answers; missing responses and provider
failures stay unknown. The archived observations contain no model answers and
are not regraded or rewritten.


Schema 2 classifies each case as `compressed`, `unchanged_control`, or
`changed_without_measured_reduction` by complete delivered prompts and measured
sizes. Each group's schedule, token counts, correctness and paired outcomes are
reported separately; unchanged controls cannot inflate a compressed-only rate.
Every planned slot remains present. `graded_answers` explicitly names the
correctness denominator; group denominators are correct plus incorrect counts.

| Observation | Correctness | Reliability status |
|---|---|---|
| Graded, correct generated answer | `true` | `answered` |
| Graded, incorrect generated answer, including nonempty wrong-format text | `false` | `answered` |
| Missing or malformed non-text response | `null` | `unavailable` |
| Completed empty response (schema 3 correction) | `false` | `answered_empty` |
| Provider/runtime failure or timeout | `null` | `provider_failure` |
| Grader exception or invalid grader return type | `null` | `evaluation_failure` |
| Offline run with no generation | `null` | `not_measured` |

`observed_accuracy` is correct / graded answers, never a rate over successful
requests silently excluding failures. Full-schedule `accuracy` remains null
unless every scheduled answer is graded. Counts of unknown responses, errors
and failure reasons remain visible. Unknowns do not become answer regressions;
paired regressions/improvements require two actual grades. Failed or incomplete
imports return exit 1 after preserving valid observations. Invalid provenance,
unknown slots or duplicates reject the import rather than producing a score.

Single-trial imports remain supported. Multiple trials use this envelope:

```json
{
  "prepared_sha256": "hash from schema-2 preparation",
  "measurement_kind": "model_generated_answers",
  "trials": [
    {
      "trial_id": "trial-1",
      "model": "exact model snapshot",
      "settings": {"temperature": 0, "max_output_tokens": 256},
      "source": "genuine response artifacts and recorded trial order",
      "responses": []
    },
    {
      "trial_id": "trial-2",
      "model": "exact model snapshot",
      "settings": {"temperature": 0, "max_output_tokens": 256},
      "source": "separate genuine artifacts for trial-2",
      "responses": []
    }
  ]
}
```

Each response uses the existing `(id, arm, prompt_sha256, answer|error)` shape.
The example has no answers and is not model evidence. Each trial retains all
its own cases, unknowns, errors, settings, source and answer-envelope hash.
Duplicate trial IDs are rejected. New batches use new output directories and
never replace earlier reports. Pooled summaries count case-trial slots, not
independent tasks; `comparable_settings` flags heterogeneous model/settings.
Do not interpret such pooling as uncertainty estimates or pool unlike settings
for an accuracy claim. Counterbalance generation order externally and keep
genuine source artifacts; import provenance is operator-supplied, not provider
authentication. Provider usage remains null because this evaluator does not
collect or infer it. Unit-test doubles are never exported as model observations.

## Review challenge set and honest negative results

The original public v1 cases are now **post-fix regression checks**, not
independent validation. `v1-regression/results.json` records 11/12 optimized
evidence checks passing: seven compressed comparisons, five unchanged controls,
and the unresolved rollback failure. The original two-negative and later
broad-fallback all-pass observations are unchanged.

Eight new cases in `answer-quality-holdout-v2` were constructed and frozen before
final rule implementation and before evaluating those rules. The source was
then locked before the first challenge observation. They cover compiler output,
exception chains, services, CI, tracing, payment/numerical IDs and ambiguous
history. They were authored by the same agent in a separate phase, not by an
independent human; their deterministic judges are independent of compressor
verification. Synthetic padding and the small sample limit realism and generality.

`holdout-first-observation/results.json` records 7/8 optimized evidence checks
passing. `aq2-implicit-destination` loses an unkeyed earlier destination. The
multi-service case is an unchanged control because automatic eligibility does
not recognize that service-prefixed workload. Neither result was used to change
the final production rules. This evaluation is now exposed; subsequent fixes
need a separate development cycle and another review challenge set. No model
answers, real LLM accuracy or broad preservation guarantee is claimed.

Both offline commands returned **1**, deliberately preserving their negative
observations. All baseline evidence checks passed; every answer grade remains
null. Issue #6 is **not ready to close**, and this does not establish v1.0 readiness.

## Reproducible provenance and integrity

`legacy-provenance-audit.json` reproduces the most recent historical raw-byte
digest exactly (`1570f46b...`). The old reports omitted the source-file map and
Git state, and hashed raw bytes from a mixed-CRLF working tree. Applying a patch
to an LF checkout therefore need not recreate that digest. It is not a source
identity assertion about today's changed implementation. Historical records
are retained; missing old provenance is a limitation rather than fabricated data.

New reports record Git HEAD, dirty status, porcelain working-tree entries,
POSIX relative source paths and **both raw and CRLF-to-LF normalized SHA-256 per
Python source file**. `implementation_sha256` hashes the canonical mapping of
path to normalized hash. The complete manifest covers all package Python files,
including the grader and provenance implementation. Imported grades also record
the grading implementation separately from preparation. No wall-clock timestamp
is inserted into deterministic observations. Git metadata captures the moment
of preparation and can legitimately differ after reports are written or committed.

The source snapshot evaluated in this historical review normalizes to
`b52520cd3a05921f96448c70f8898772d83a67bfaa9b97d94ed9763ccc40db3b`.
This historical manifest is in the challenge source lock and both new evaluations.
Verify an archived observation against a checkout without rerunning compression:

```bash
PYTHONPATH=src .venv/bin/python -m promptsieve.benchmark.answer_quality verify-provenance --report benchmarks/answer-quality-review-v2/holdout-first-observation/results.json --repository .
```

Source additions, missing files and normalized-content differences fail;
line-ending-only differences are reported separately. Changing Git HEAD alone
does not invalidate an unchanged source snapshot. This command passed with no
mismatches. Source metadata in archived observations describes those snapshots,
not every future checkout; integrity tests therefore bind manifests to reports
without requiring future production to equal historical code.

`artifacts.json`, `supplemental-artifacts.json`, the v2 freeze/source lock and
its integrity manifest cover the new observations. Tests detect unintended
changes to their bytes and summaries. `.gitattributes` pins benchmark artifacts
and the development reproduction fixture to LF for Windows checkouts. The
original v1 fixture and observation hashes are checked separately.

## Validation and exact commands

`validation.json` contains historical results and portable command equivalents;
its machine-specific invocation paths were explicitly redacted in the second review. Focused validation:

```bash
PYTHONPATH=src .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_log_context.py tests/test_log_context_review.py tests/test_answer_quality.py tests/test_answer_quality_review.py tests/test_safety_fallback.py tests/test_cli_security.py tests/test_bench_cli.py tests/test_logs.py tests/test_log_formats.py tests/test_optimizer.py tests/test_phase3_reliability.py
```

**279 passed**. This includes #7 original recovery, output/exit handling,
safe failure, preservation and CLI checks. Full repository validation:

```bash
PYTHONPATH=src .venv/bin/python -m pytest -q -p no:cacheprovider
```

**596 passed, 27 optional tests skipped**, in 152.08 seconds. No skipped backend
or platform is implied to have been validated. No Windows or actual Rust compiler
execution occurred locally. Existing CI has no configured formatter, linter or
type checker. Syntax compilation and tracked whitespace checks passed:

```bash
PYTHONPYCACHEPREFIX=benchmark-results/pycache-review .venv/bin/python -m compileall -q src/promptsieve/strategies/logs.py src/promptsieve/benchmark/answer_quality.py src/promptsieve/benchmark/provenance.py scripts/measure_log_review.py tests/test_log_context.py tests/test_log_context_review.py tests/test_answer_quality.py tests/test_answer_quality_review.py
git -c core.whitespace=cr-at-eol diff HEAD --check
```

Recorded offline evaluations (use new directories for repeats):

```bash
PYTHONPATH=src .venv/bin/python -m promptsieve.benchmark.answer_quality offline --cases benchmarks/answer-quality-v1/cases.jsonl --evaluation-role post_fix_regression --output benchmarks/answer-quality-review-v2/v1-regression
PYTHONPATH=src .venv/bin/python -m promptsieve.benchmark.answer_quality offline --cases benchmarks/answer-quality-holdout-v2/cases.jsonl --evaluation-role prospective_holdout --output benchmarks/answer-quality-review-v2/holdout-first-observation
```

These output directories already exist and are immutable. The first holdout must
not become a tuning loop. Reproduction/performance commands used:

```bash
PYTHONPATH=src .venv/bin/python scripts/measure_log_review.py --output benchmarks/answer-quality-review-v2/reproduced-after.json --sizes 1000,10000,50000
PYTHONPATH=src .venv/bin/python scripts/measure_log_review.py --output benchmarks/answer-quality-review-v2/performance-100k.json --sizes 100000
```

Independent change-set validation extracted read-only `git archive HEAD` into
temporary directories and overlaid only the selected files. No commit or index
change was made. Benchmark-only: **53 passed**; production-only: **26 passed**.
The exact temporary-root/environment commands are in `validation.json`. The
benchmark archive used the original production implementation; the production
archive had no new answer evaluator. Latest artifact-integrity tests additionally
check the supplemental metadata without running the challenge set again.

## Two independently reviewable change sets

No staging, committing or pushing was performed. Existing user staging remains
for the user to reorganize. Shared-file changes should be selected by hunk:

| Set | Files/hunks |
|---|---|
| A — benchmark infrastructure | `src/promptsieve/benchmark/answer_quality.py`, `provenance.py`; `tests/test_answer_quality*.py`; all `benchmarks/answer-quality-*` fixtures, historical/new observations and documentation; `benchmarks/README.md`; benchmark JSONL inclusion in `MANIFEST.in`; benchmark LF rule in `.gitattributes` |
| B — production safeguards | `src/promptsieve/strategies/logs.py`; `tests/test_log_context*.py`; `tests/fixtures/log-context-review.jsonl`; `scripts/measure_log_review.py`; root README log-strategy row; test-fixture inclusion in `MANIFEST.in`; test-fixture LF rule in `.gitattributes` |

Recorded comparisons in set A describe the reviewed combined working tree, not
a claim that a benchmark-only checkout already has set B. Verify source hashes
before treating any archived observation as a result for a different checkout.
`optimizer.py`'s broad veto was removed back to HEAD; do not bundle unrelated
pre-existing line-ending differences into either commit. Similarly, leave the
other pre-existing workflow/security/review/CSV differences outside these sets.

Suggested conventional commits:

```text
test(bench): add independent quality trials, reliability and source provenance
fix(logs): preserve structured context without broad keyword fallbacks
```

Do not close #6 yet: genuine separately approved model-answer measurements,
broader external holdouts and resolution or an explicit policy for unsupported
historical dependencies remain outstanding. There is no new LLM accuracy result
or release authorization in this work.
