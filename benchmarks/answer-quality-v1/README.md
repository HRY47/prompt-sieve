# Independent answer quality — issue #6

This suite adds 12 newly authored, public synthetic prompts to the existing
`promptsieve.benchmark` package. It reuses `bench.load_cases`, the production
optimizer, and the existing JSON/JSONL reporting convention. It adds no model
runner, service, or dependency. Subsequent production safeguards are documented
in [context-safeguards.md](context-safeguards.md). Stable `fast` mode with
`auto` strategies is evaluated; experimental ML and multilingual compression
are outside this suite. No v1.0 release claim follows from implementing it.

Issue #6's complete description, retrieved through GitHub's API, is:
“Test on new, unseen prompts. Measure which answers improve, regress, or stay
correct after compression.” There are no additional acceptance checkboxes or
comments on the issue at implementation time. These fixtures are disjoint from
the earlier 120-case language/model corpus and coding-task suites. They were
authored for this work and smoke-tested during construction, including making
diagnostic workloads recognizably timestamped logs. They are now exposed
evaluation data, **not a blind or representative real-world holdout**. Freeze a
new holdout before tuning or claiming generalization. Never retune compression
or change reference answers to make this suite pass.

Current schema-3 methodology and production behavior are documented in the
[review response](../answer-quality-review-v3/README.md). The first two JSON
observations remain immutable history. This public v1 corpus is now used only
for post-fix regression checks, not independent validation.

## Three kinds of evidence

| Measurement | What it establishes | What it does not establish |
|---|---|---|
| This suite's offline preparation | Exact essential lines, their multiplicity/order, delivered prompts, selected/skipped/fallback compression, local token estimates | Whether an LLM understands the prompt or answers correctly |
| Existing issue #5 fixture/reference repairs | Public and external checks accept known repairs; delivery/grading plumbing works | Autonomous model or agent task success |
| This suite's imported generations | Paired answers match independent authored references, for the recorded model/settings/source and prompt hashes | Independently verified provider execution, billing, coding-agent behavior, or population-level accuracy |

An offline preparation has `model: null`, `provider_usage: null`, and both answer
accuracies **null**. No expected answer is substituted for a generation. Tests
fabricate answers only to test graders and never export them as model evidence.
No actual model answers were collected for this work. Historical issue #5 and
phase3 reports are left unchanged and are not pooled into this suite.

## Fixtures and independent judges

`cases.jsonl` uses the existing case format and confined `prompt_file` loading.
It adds `suite_version`, `category`, `grading`, `essential_lines`, and
`reference_basis`. The latter explains each reference independently of the
compressor. Essential lines must exist in order in the original fixture or
loading fails. IDs must be unique, references nonempty, and JSON references valid.

| Cases | Reference task |
|---|---|
| `fact`, `code` | Known geometric definition and independently calculated integer expression |
| `structured` | All JSON fields, values, nested objects, string IDs, false/zero/null |
| `constraints`, `superseded` | Explicit prohibition, destination/order, obsolete versus current identifier |
| `python-error`, `compiler` | Failing file, line, exception/key, compiler code and expected/found types |
| `command`, `ci-traceback`, `test-diagnostic` | Exact quoting/flags/paths, prefixed traceback, fully qualified test identifier |
| `buried-context`, `request-binding` | Earlier context required to interpret a later error, beyond simple error-line retention |

Offline evidence uses exact complete lines (including indentation), order, and
multiplicity. It never calls `preservation`, `LogCompressor.verify`, or
`LogCompressor.altered`. It is intentionally a limited information check: it
cannot prove semantic sufficiency, detect every possible misleading addition,
or predict whether a model could infer or retrieve missing facts.

Answer grading is deterministic and independent of compression:

- `literal`: case-sensitive equality after trimming outer whitespace. Extra
  prose, substrings, alternative answers, modified identifiers, and casing fail.
- `json`: strict JSON with exactly the reference keys, types and values; key
  order/formatting may differ. Duplicate keys, NaN/Infinity, code fences, extra
  fields and bool/number or string/number substitutions fail. Numeric lexical
  types remain strict (`1.0` differs from integer `1`); this is a format task.

These rules deliberately reject some semantically equivalent free-form answers.
Questions request the precise format. There is no model-as-judge and no
agreement-with-baseline proxy: two identical wrong answers remain both wrong.

## Run offline, without downloads or APIs

From a checkout with development dependencies already installed:

```bash
PYTHONPATH=src .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_answer_quality.py
PYTHONPATH=src .venv/bin/python -m promptsieve.benchmark.answer_quality offline \
  --cases benchmarks/answer-quality-v1/cases.jsonl \
  --output benchmark-results/answer-quality-local
```

Use `python` after installing the checkout on Windows, or
`.venv\Scripts\python.exe`; the implementation uses portable Python paths and
no shell commands. Every output directory must be **new**. No reports are
overwritten. An offline command writes all records before returning exit 1
when evidence, optimization, or measurement fails. Negative results are data,
not permission to discard that run. Ordinary unit tests test this behavior and
remain green even when the corpus exposes an information loss.

`results.json` contains the full schedule, both prompts/hashes, references,
case-level decisions, failures, missing counts, per-arm observations and summary.
`requests.jsonl` has only case ID, arm, complete prompt and hash; it excludes
reference answers and graders. Questions are appended after compression, as in
the existing answer benchmark, and are included in token counts. Do not supply
`results.json` to a model: that would leak references.

The suite uses the deterministic dependency-free heuristic counter. These are
**estimated text tokens**, not provider usage or chat-framing counts. The ratio
is optimized/original tokens, including questions; lower is smaller. It is not
a successful-optimization score. Null means unavailable, never zero. Aggregate
token sums and ratio are null if any scheduled count is missing. Reports record
suite content hash, evaluator/compressor source hash, settings, Python version
and package version. Schema 3 records Git HEAD/dirty status and per-file raw
and LF-normalized source hashes. Observations are deterministic; the complete
report is identical only when source, environment and recorded Git state are
identical. See the review response for source verification commands.

## Grade separately collected model answers

This command **does not run a model**. Collection requires separate approval for
model, provider, settings, trial count, costs, and any agent runs. Existing
`promptsieve.bench.get_runner` adapters can supply answers after that approval;
do not substitute a fixture extractor or reference repair for a model. Use the
frozen `requests.jsonl` prompts unchanged, with identical generation settings
for both arms. Counterbalance ordering in repeated trials, retain each trial
separately (including failures), and record the order in the source artifact.
Keep references outside the model context. Archive genuine source responses
and provenance; do not fabricate provider usage.

The import is a UTF-8 JSON object with this shape (placeholders are not results):

```json
{
  "prepared_sha256": "artifact_sha256 from offline results.json",
  "measurement_kind": "model_generated_answers",
  "model": "exact model/snapshot identifier",
  "source": "path or identifier of genuine generation artifacts and trial order",
  "settings": {"temperature": 0, "max_output_tokens": 256},
  "responses": [
    {
      "id": "aq1-fact",
      "arm": "baseline",
      "prompt_sha256": "matching hash from requests.jsonl",
      "answer": "actual generated text goes here"
    }
  ]
}
```

Each scheduled `(id, arm)` has at most one response **per trial**. Schema 3
also accepts a top-level `trials` list, each with a unique `trial_id`, model,
settings, source and responses; see the review response for the full format. Replace `answer` with
`error` and a nonempty reason for a failed request. Record timeouts/errors
explicitly. Omitted or malformed non-text responses remain unavailable; completed empty
text answers count as incorrect attempts. Provider
failures have their own status and unknown correctness. Unknown/duplicate slots, wrong prompt/run hashes, missing
model/settings/source, or non-model measurement labels reject the import.
Artifact hashes detect accidental mismatches, not malicious provenance forgery.

```bash
PYTHONPATH=src .venv/bin/python -m promptsieve.benchmark.answer_quality grade \
  --prepared benchmark-results/answer-quality-local/results.json \
  --answers path/to/genuine-answers.json \
  --output benchmark-results/answer-quality-graded-trial1
```

Generated answers are retained in the new report; use only public fixture data
and review artifacts before sharing. This evaluator does not collect provider
usage; all such fields stay null with a reason. No API cost is inferred.

## Scoring, coverage, and release decisions

Every scheduled case remains in the denominator and report. Each arm separately
tracks correct, incorrect, unmeasured, answer status, and evidence failures.
Completed generated text answers, including empty text, can be graded correct
or incorrect; an empty completion is incorrect against a nonempty reference. Provider/runtime failures, unavailable responses and grading failures
have separate reliability statuses and unknown correctness. Nonempty answers
that violate the required output format are incorrect answers, not grader errors. Full-schedule `accuracy` is
null if any answer is unknown; `observed_accuracy` separately describes measured
slots and cannot stand in for full coverage. Schema 3 reports compressed
comparisons separately from unchanged-output controls, with explicit graded
denominators and failure counts per arm and per trial. The report partitions pairs into
regressions (baseline right, optimized wrong), improvements, both correct, both
wrong, and incomplete. Evidence losses never imply an unmeasured answer grade.

Compression tracks compressed/skipped/fallback, an independent failure flag,
warnings and rejected-candidate reasons. Skipped rows remain in accuracy and
token totals. A strategy failure can coexist with a compressed surviving
candidate; it is still reported as an optimization failure. Unexpected evaluator
optimization exceptions retain the exact original and continue to later cases.
Measurement errors become null counts with reasons. Imported grades exit 1 for
any incorrect answer, incomplete pair, evidence/optimization failure or missing
measurement, after writing the full report. A green exit alone cannot establish
v1.0 readiness or general model accuracy.

The initial offline observation has 12/12 baseline evidence checks passing,
10/12 optimized evidence checks passing, 7 compressed and 5 skipped cases.
Both earlier-context tasks lose essential lines. These are documented negative
offline results, **not actual model regressions**. `offline-results.json` retains
the complete observation, including all unmeasured answer slots. The production
compressor had not yet been changed in that initial benchmark-only phase.
Later production changes are a separate change set; they do not turn this
exposed corpus into independent validation.

The historical [context-safeguards observation](offline-context-safeguards.json)
reported all 12 evidence checks passing, including a whole-input fallback.
Independent review found that fallback overaggressive; it has been removed.
The current compressor retains explicit request mappings but the ambiguous
rollback dependency remains a documented negative case. Neither historical
observation is overwritten or presented as current independent validation.

Issue #6's infrastructure is implemented. Its empirical request to measure
answers on new prompts remains pending separately approved genuine model runs;
this work does not justify closing that empirical requirement or releasing v1.0.
