# Issue #6 implementation and validation

This records the **initial benchmark-only phase**, not the current combined
working tree. Production changes followed and were revised after independent
review. See the [current review report](../answer-quality-review-v2/README.md)
and its separate benchmark/production commit map. Historical observations below
remain unchanged; current methodology uses schema 2.

## Acceptance checklist

The complete [issue #6](https://github.com/HRY47/prompt-sieve/issues/6) description
was retrieved through GitHub's API. It asks for new unseen prompts and for
measuring answers that improve, regress, or stay correct after compression.
It contains no further acceptance checklist; it had zero comments when read.

- [x] Review the existing infrastructure, fixtures, reports, and completed #5/#7 work.
- [x] Add new versioned prompt fixtures, independently specified answers and essential evidence.
- [x] Compare baseline and delivered optimized prompts, including skipped/fallback cases.
- [x] Grade independent references deterministically; separate paired outcomes and coverage.
- [x] Preserve negative observations, missing slots/counts, request failures, and their reasons.
- [x] Separate offline information checks, existing reference-repair fixtures, and model generations.
- [x] Provide local commands, machine-readable observations, provenance, and regression tests.
- [x] Validate safety/preservation and the repository suite without live model calls.
- [ ] Collect genuine paired model answers on new prompts under separately approved settings.
- [ ] Establish empirical answer-quality preservation adequate for a stable v1.0 release.

The new corpus was authored for this implementation and smoke-tested during
construction. It is now exposed evaluation data, not a blind holdout. This work
finishes benchmark infrastructure, not the empirical model-measurement request.
**Keep #6 open pending approved genuine model measurements.** Do not treat this
as v1.0 release approval or automatically close the issue.

## Requirements already implemented before this change

- `promptsieve.bench` had baseline/optimized model runners, reference scoring,
  agreement-versus-correctness separation, paired outcomes, and JSONL exports.
  Its permissive text scorers remain unchanged for compatibility.
- Issue #5 added reproducible paired coding tasks, independent public/private
  graders, reference repairs, production-delivery verification, missing usage
  reporting, negative/missing session retention, and explicit live-run approval.
  Existing fixture and live reports remain separate, unchanged evidence.
- Issue #7 retained originals, saved shortened stdin privately, checked retained
  log lines, protected commands/diagnostics, and added strategy/runtime/run-command
  fallback tests. This implementation reuses those production behaviors.
- Existing scripts include earlier local-model/multilingual results. They are
  neither new holdouts nor evidence for the new suite, and were not rerun.

## New files and changes

| Location | Change |
|---|---|
| `src/promptsieve/benchmark/answer_quality.py` | Offline preparation and imported-answer grading inside the existing benchmark package; independent exact-line/text/JSON judges; coverage, provenance, failures, hashes, and exclusive output directories |
| `tests/test_answer_quality.py` | 44 deterministic evaluator tests; synthetic unit-test answers never exported as model evidence |
| `benchmarks/answer-quality-v1/cases.jsonl`, `prompts/*.txt` | 12 new cases covering facts, code, structured output, constraints, paths, commands, diagnostics, and context-dependent interpretations |
| `benchmarks/answer-quality-v1/offline-results.json` | New complete offline observation, including both information losses and all unmeasured answers |
| `benchmarks/answer-quality-v1/README.md` | Scoring, limits, reproduction and import format, coverage policy, and release implications |
| `benchmarks/README.md` | Link to the new suite |
| `MANIFEST.in` | Include benchmark JSONL case files in source distributions |

During that initial benchmark-only phase, no compression algorithm, existing test expectation, experimental feature,
historical result, version number or release state was changed. Pre-existing
working-tree line-ending differences were preserved. No push, publication,
release, tag, model execution, or GitHub issue mutation was performed. This is
not a claim that the later production safeguard changes are benchmark-only.

## Validation commands and results

Run from the repository root in the existing Linux Python 3.12 environment.
No dependencies were downloaded and no model or agent was invoked.

Focused benchmark, preservation and safety validation (169 passed):

```bash
PYTHONPATH=src .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_answer_quality.py tests/test_safety_fallback.py tests/test_core.py tests/test_logs.py tests/test_log_formats.py tests/test_optimizer.py tests/test_backend_contracts.py tests/test_phase3_reliability.py tests/test_bench_cli.py
```

Full repository suite (560 passed, 27 skipped, 131.03 seconds):

```bash
PYTHONPATH=src .venv/bin/python -m pytest -q -p no:cacheprovider
```

The full suite collected before the final frozen-observation integrity test
was added. The final evaluator suite, including that additional test, was then
verified separately (44 passed, 9.75 seconds):

```bash
PYTHONPATH=src .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_answer_quality.py
```

The focused and full suite results plus the final evaluator run cover every
current test; skipped optional integration tests do not establish compatibility
with unexecuted models/backends. Windows execution was not performed locally.
The evaluator requires only Python and the existing dependency-free counter.

Syntax compilation and tracked whitespace validation passed:

```bash
PYTHONPYCACHEPREFIX=benchmark-results/pycache-issue6 .venv/bin/python -m compileall -q src/promptsieve/benchmark/answer_quality.py tests/test_answer_quality.py
git -c core.whitespace=cr-at-eol diff --check
```

New files were also checked for trailing whitespace. No formatter, linter or
type-checker command is configured in `pyproject.toml` or repository CI, so no
unconfigured tool was installed or substituted.

Final offline observation command:

```bash
PYTHONPATH=src .venv/bin/python -m promptsieve.benchmark.answer_quality offline --cases benchmarks/answer-quality-v1/cases.jsonl --output benchmark-results/answer-quality-issue6-final
```

It wrote all observations and returned **1**, deliberately, because independent
evidence checks failed on two cases. This is a preserved negative benchmark
result, not a failing harness test. Its exact `results.json` bytes were copied
with exclusive creation to the new `offline-results.json`; no historical file
was overwritten. Output paths in examples must be new on subsequent runs.

Suite SHA-256: `cee12dbd34e8e44fae86606cedd4c31400df6c07ac7e87a853332dff5f551934`.

Observation SHA-256: `bdf683700b5b5a1e1a6f9a8fc2c60ccfa10da7527258a5ff369f6883775d24f4`.

## Quality findings and limitations

- Baseline essential evidence: 12/12 preserved. Optimized: 10/12 preserved.
  Seven cases compressed; five passed through unchanged. No optimization or
  token-measurement failures occurred in this observation.
- `aq1-buried-context`: an earlier rollback-target selection is omitted while
  the later migration error remains. The selected rollback target cannot be
  recovered from the delivered prompt alone.
- `aq1-request-binding`: a request-to-tenant mapping is omitted while the later
  request failure remains. Error-line retention alone does not preserve the
  information needed to identify the tenant.
- These are offline information losses, not measured model-answer regressions.
  All 24 answer slots and both accuracies remain unmeasured/null. No responses,
  usage or accuracy were invented, and no compressor fix was made for scoring.
- Token values are heuristic text estimates, including appended questions.
  They are not provider usage, billing evidence or a successful-task savings
  claim. Every scheduled case remains in the aggregate.
- Strict literal/JSON grading intentionally penalizes incorrect format, casing,
  identifiers, extra alternatives and wrong types. It is not a general semantic
  judge. Authored essential lines are a limited sufficiency check, not a proof.
- Imported model provenance is operator-supplied. Hashes bind answers to the
  frozen prompts and catch accidental mismatches; they cannot authenticate a
  provider generation. Keep genuine source artifacts and repeat/counterbalance
  trials before broader claims. Existing issue #5 agent evaluation remains the
  independent mechanism for actual coding-agent outcomes.

## Suggested Git text

Conventional commit:

```text
test(bench): add independent answer-quality fixtures and grading
```

No closing comment is recommended yet. Suggested accurate progress comment:

> Added answer-quality-v1: 12 new prompt fixtures, independent exact-reference
> grading, frozen baseline/optimized requests, coverage-aware paired outcomes,
> and offline-only reproducibility tests. The full suite passed (560 tests,
> 27 skipped); the final evaluator suite passed all 44 tests. Offline checks
> retain two context-loss cases: rollback-target selection and request-to-tenant
> binding. No models were run; answer accuracy remains unmeasured. Keeping #6
> open until separately approved genuine paired model measurements are recorded.

After those measurements exist, a closing comment should link their actual
artifacts, model/settings, coverage, all regressions and improvements, and the
disposition of the two information losses. Do not prefill those results.
