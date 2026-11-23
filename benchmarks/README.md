# Paired coding workload benchmark

The [answer-quality-v1 suite](answer-quality-v1/README.md) addresses issue #6
using new prompt fixtures, independent exact-reference grading, offline
information checks, and hash-bound imports of separately collected model answers.
Offline accuracy stays null; missing and negative observations remain visible.
The [independent review response](answer-quality-review-v2/README.md) documents
schema-2 trial/reliability reporting, reproducible source provenance, production
regressions, and the separately versioned review challenge set.

This is the v0.2 benchmark framework for issue #5. The separate `prompt-sieve
bench` command remains an answer-comparison experiment. This framework measures
production integration output and independent coding-task checks in disposable
Git repositories.

The [five-task real-agent pilot](pilot-v1/README.md) adds fresh tasks, a model-free
dry run, a concrete ten-session subscription plan, and an explicit approval gate.
Its [issue #5 result](pilot-v1/issue-5-pilot.md) records the early stop after two
live sessions: the enabled agent did not invoke the wrapper. The remaining eight
sessions were not started; no compression savings were established.

The [activation-v2 protocol](activation-v2/README.md) repairs that delivery path.
Its two-session plan awaits separate approval. Offline checks use identical
prompts and task trees, mandatory condition routing, and strict transcript
verification. Automatic-hook adoption is a separate experiment.

The [phase3-v1 preparation](phase3-v1/README.md) proposes the four remaining pilot tasks plus two new holdouts, two counterbalanced paired trials each (24 sessions). Its [offline report](phase3-v1/report.md) and frozen plan await new live approval.

The checked-in [fixture report](results/fixture-v1/report.md) is **local synthetic
fixture validation**, not a coding-agent or real-world savings result. No paid
model calls or agent sessions were used to produce it.

## Reproduce the local experiment

Python 3.10+, Git, and the development dependencies are required. Run from the
repository root. Installation commands can download packages; the fixture runner
does not call a model or a token-count API.

```bash
python -m venv .venv
.venv/bin/python -m pip install -r benchmarks/requirements-local.txt
.venv/bin/python -m pytest tests/test_real_world_benchmark.py -q -p no:cacheprovider
mkdir -p benchmark-results
.venv/bin/python -m promptsieve.benchmark plan \
  --mode fixture --integration all --repeats 3 \
  --counter tiktoken:o200k_base --billing local \
  --output benchmark-results/fixture-plan.json
.venv/bin/python -m promptsieve.benchmark run \
  benchmark-results/fixture-plan.json --output benchmark-results/fixture-v1
```

The requirements file pins the direct dependencies of the sample run; Python,
platform and tokenizer vocabulary hashes are recorded in `results.json`.
For other dependency versions, generate a fresh plan and retain its provenance.

Use `Scripts/python.exe` instead of `bin/python` on Windows. Live transport shims
currently require POSIX; local fixture replay is supported independently.
Tiktoken may download its public vocabulary on first use. To use an existing
cache, set `TIKTOKEN_CACHE_DIR` to it. `--counter heuristic` needs no tokenizer
dependency and labels all token counts as estimates. For a free local model's
exact tokenizer, use `--counter tokenizer-file:/absolute/path/tokenizer.json`
(the `tokenizers` package is required); the vocabulary hash is recorded. No model
or tokenizer downloads are implicit for this local-file option.

`plan` creates no sessions. The full matrix above is 24 tasks × 3 integration
conditions × 2 arms × 3 repeats = 432 **fixture** attempts. To run a quick smoke
test use `--tasks bounds-inclusive,short-source,typescript-null --repeats 1`.
The output directory must be new: previous observations are never overwritten.

The checked-in sample used the command above with an explicit temporary
tiktoken cache. Timing and footer-token counts can vary with paths, process
startup, filesystem, OS and system load. Reproduction means identical task and
implementation hashes and comparable measurement settings, not byte-identical
timings. Plan hashes also include settings and schedule.

## Tasks and isolation

`promptsieve.benchmark.corpus` defines 24 newly authored synthetic tasks, separate
from all prior PromptSieve fixtures. There are 20 source repairs (off-by-one,
median, order preservation, falsey configuration, shared mutable state, UTF-8,
CSV, rounding, paths, versions, timezone conversion, exception handling, binary
search, serialization, generators, syntax, and short everyday edits) and four
build/install diagnoses (TypeScript, C, Rust, dependency conflicts). Four short
coding tasks require output to pass through unchanged.

The verbose Python workloads execute trivial smoke assertions and the public
target check. The compiler/install logs are generated diagnostic fixtures; no
external compilers or package installations are represented as having run.
These tasks have not been used to design or tune existing safeguards. They are
now exposed evaluation data: tuning against them requires a new holdout before
claiming generalization. Freeze new tasks and their checks before evaluating.

Every pair starts from an identical, locally committed seed. Each arm and retry
receives a separate disposable clone with the same commit, files and environment.
No changes or Git worktrees are made in the user's checkout. Git hooks and global
Git configuration are disabled for seed/clone operations. Task and arm order are
randomized reproducibly. Attempts are sequential, with fresh agent sessions.

Reference repairs and independent checkers stay outside the working repository.
The checker compiles current source bytes directly to avoid stale Python bytecode
after same-length edits. Workload edits fail verification. Every original source
must fail its private checks and every reference repair must pass; this is tested.

In fixture mode an oracle applies the known repair only after the diagnostic
survives and the unchanged-output control passes. This validates plumbing,
preservation and scoring. **It cannot measure whether a model could solve the
task or recover omitted details.** Git repositories isolate files, not arbitrary
process privileges; live agents must run on an isolated disposable host.

## Measurement schema

The exports are `plan.json`, `results.json` (per attempt), `results.csv`,
`summary.json` and `report.md`. JSON is the full-fidelity format. CSV null usage
becomes an empty cell. All values are measured locally unless labeled otherwise:

| Field | Interpretation |
|---|---|
| `trace[].raw_text_tokens`, `visible_text_tokens` | Tokenizer counts of tool output before/after, including integration footers in visible output. Heuristic mode is an estimate. |
| `raw_serialized_tokens`, `visible_serialized_tokens` | Counts with representative JSON tool-result framing, response metadata, and wrapper command metadata. Host serialization can differ. |
| `prompt_text_tokens`, `skill_text_tokens` | Task/treatment instructions and an allowance for the entire installed skill. Skill loading is not presumed proven. |
| `single_exposure_request_proxy_tokens` | Prompt + skill allowance + serialized results, each counted once. Estimated request input, **not** cumulative model input across turns. Missing framing observations make this null. |
| `usage.input_tokens`, `output_tokens`, `reasoning_tokens`, `cached_input_tokens`, `cache_write_tokens` | Actual CLI-reported usage, when present; null in fixtures or when omitted by the CLI. CLI/provider accounting is not independently audited. |
| `estimated_api_cost` | Estimated list-price cost from reported usage and the supplied price snapshot; never an invoice. |
| `metrics` | Wall time, harness CPU, child CPU delta and optional sampled process-tree RSS. GPU memory is null. |
| `verification_metrics` | Independent grading time/resources, excluded from execution latency. |
| `trace[].overhead_seconds` | Production compressor pipeline overhead, including private storage/footer handling. Excludes command execution and token measurement; probe startup is still in total execution time. |
| `trace[].evidence` | Emitted hook/wrapper response, fixture contract, or an observed matching result in the agent transcript. |

The `o200k_base` fixture result is an exact count for that encoding, **not** a claim
that every Codex or Claude model uses it. Verify the selected target model's
tokenizer and version before using local counts as that model's text counts.
There is no public exact local Claude tokenizer assumed here. A locally available
target tokenizer JSON can be supplied; otherwise label the local counts as a
proxy. Anthropic's remote `count_tokens` endpoint is deliberately not called by
this harness. Its request estimate, if collected in a separately approved
extension, would still not be actual generation usage.

CPU/RSS includes the recorder and Python processes. RSS is sampled every 20ms
and sums process memory, so it can double-count shared pages and miss short-lived
children. It is not a measurement of the remote model's memory or compute.

## Usage reporting investigation

Local inspection: `codex-cli 0.169.0`; `codex exec --help` supports `--json`,
`--ephemeral`, explicit `--model`, `--sandbox workspace-write`,
`--ignore-user-config`, and `--ignore-rules`. Only help/version inspection was
performed. Claude Code was not installed on the measurement host.

[Codex noninteractive documentation](https://developers.openai.com/codex/noninteractive)
describes JSONL events; completed-turn usage provides input, cached input and
output. The [official SDK event schema](https://github.com/openai/codex/blob/main/sdk/typescript/src/events.ts)
also documents optional-version-dependent reasoning and cache-write categories.
The parser sums completed-turn usage once and keeps absent categories null.
It never estimates reasoning from reasoning-message text or retains that text.

[Claude Code structured output](https://code.claude.com/docs/en/headless)
and the [SDK usage type](https://code.claude.com/docs/en/agent-sdk/typescript)
provide result usage, cache read/creation categories, and per-model statistics.
The parser uses the single fresh-session `result.usage` aggregate; it does not
add streaming snapshots or `modelUsage` on top. Multiple cumulative results are
rejected. `total_cost_usd` is retained as `client_estimated_cost_usd`, because
[Claude documents it as a local estimate](https://code.claude.com/docs/en/costs),
including for subscription sessions. Reasoning remains null unless a distinct
supported reported field exists. Normalization treats reasoning as a subset of
output, never as extra billable tokens.

OpenAI's total input includes cached input. Anthropic's ordinary input excludes
cache reads and writes, which are added when constructing total input. Cache
writes with different TTLs are priced separately when reported. Unknown TTLs
leave the estimate null unless the price file explicitly supplies an assumption.
Auxiliary Claude models cause costs to remain unavailable rather than being
silently priced as the requested main model.

## Integration evidence

Claude conditions run the production PostToolUse handler enabled and with
`PROMPTSIEVE_HOOK=off`. JSON includes all original response metadata.
[The documented hook contract](https://code.claude.com/docs/en/hooks#posttooluse-decision-control)
requires a correctly shaped `updatedToolOutput`; the local contract test cannot
prove a particular host accepted it. Live runs only mark compression
`model_visible_transcript` when a corresponding tool result contains the same
output hash or storage-footer hash. If the CLI omits transformed results, evidence
remains emitted-only: capture an appropriately redacted SDK/model-request trace
in a further approved test before claiming host-visible compression. No marker
in installation state is counted as verification.

Live emissions without matching transcript evidence cannot contribute displayed
model-visible text savings or request-proxy savings. When a tool-use ID or raw
hash establishes that the host returned the original output, the emitted and
observed results are distinguished and the rewrite is marked unverified.

Codex conditions use the production explicit `prompt-sieve run --` wrapper and,
separately, an installed project skill invoked with `$prompt-sieve`. The fixture
skill condition checks installation, wrapper stdout, and instruction cost only.
In a live skill run `bench-tool` is a pass-through recorder: it does **not** force
compression. Only actual wrapper use can change output. The initial diagnostic
uses the same recorder in both arms. An instrumented `prompt-sieve` shim taps the
real wrapper's captured output without rerunning the original command. Nested
recorders are suppressed. The emitted bytes are the production wrapper's bytes.

Eligible outputs meet the production length/log gates (and the hook's exact
command/background/tool guards). Results track eligible outputs, changed outputs,
matching model-visible results, disabled/skipped outputs, retries and failures.
The production integrations do not expose finer reasons for a final unchanged
eligible output: the report labels this combined safeguard/no-gain/storage-fallback
category instead of inventing a reason. Fallback behavior is also exercised in
the existing integration tests and new measurement-contract tests.

## Actual coding-agent evaluation — approval required

No actual-agent results are included. First obtain approval for the exact model,
integration, task subset, repeats, retry limit, timeout and maximum spend. Start
with a small smoke run, inspect usage and model-visible evidence, then separately
approve the full matrix. A 24-task, one-integration, three-repeat plan is **144
sessions** before retries; each additional integration is its own experiment.

Prepare a disposable POSIX host/container with the same Python, Git, CLI versions,
environment, model ID and tokenizer in both arms. Authenticate there without
putting credentials into this repository or reports. Remove user-scope
PromptSieve skills/plugins, personal agent instructions, automatic memory, other
hooks, and unrelated MCP servers. The harness declines user-scope PromptSieve
skills; `--isolated-host-confirmed` is an operator attestation for the rest.
Keep API routing, service tier, cache policy, reasoning settings and CLI settings
fixed. Claude uses project settings and an empty explicit MCP configuration.
Codex ignores user config/rules, but these options alone do not isolate all
global discovery. CLI option compatibility must be checked on the pinned host.

Prepare a plan without starting a session:

```bash
.venv/bin/python -m promptsieve.benchmark plan \
  --mode agent --integration codex-wrapper --model PINNED_MODEL_ID \
  --tasks bounds-inclusive,short-source --repeats 2 --retries 0 \
  --timeout 180 --reasoning-effort medium --counter tiktoken:o200k_base \
  --billing subscription --output benchmark-results/codex-smoke-plan.json
```

Use `--integration codex-skill` or `claude-hook` for separate experiments. Claude
honors `--max-turns`; unsupported common sampling controls are recorded as null.
No CLI run resumes a previous session. Model nondeterminism, cache warming and
service load remain confounders; randomization and repeated pairs address some
variation but do not remove them. A timeout is a failure and kills the process
group. The harness adds no hidden retry; CLI/provider internal retries may not be
observable. No model command is executed unless both flags below are present:

```bash
# Execute only after the user approves this concrete plan on the isolated host.
.venv/bin/python -m promptsieve.benchmark run \
  benchmark-results/codex-smoke-plan.json \
  --output benchmark-results/codex-smoke \
  --prices benchmarks/prices.example.json \
  --approve-agent-runs --isolated-host-confirmed
```

The supplied pricing file is a dated example snapshot, not a guarantee about
availability, model mapping, current prices or contracted billing. Review and
update its exact model keys and source URLs before approval. Cost estimates
include unsuccessful attempts and retries; total estimated cost divided by
successful tasks is emitted only when every relevant attempt has valid usage
and price categories. Subscription results must be described as usage reductions,
even if a hypothetical API equivalent is calculated.

Success requires independent expected outputs/tests, immutable workload files,
no CLI failure and no timeout. A smaller failed optimized run is recorded as a
regression and cannot count as a successful optimization. Aggregate tables retain
failed pairs; a separate successful-pairs savings field excludes their apparent
savings. JSON records paired improvements, both-failed cases and retry counts.

Bootstrap intervals resample tasks, retaining repeats and paired arms together.
They describe this corpus only, not a representative real-world population.
Report all task-level results, failed runs, missing usage, unverified compression
and price assumptions. Do not select only favorable tasks for the README.

## Data handling and README claims

Raw agent event streams and stderr are not exported. Instrumentation retains
counts, hashes, statuses and costs; production raw logs live in private temporary
directories removed with the disposable runs. CLI-created session files outside
those directories are the operator's responsibility on the isolated host.
Plans contain only these public synthetic task prompts and references. Never add
private repository tasks without first designing and auditing a redacted export.
Default output is under ignored `benchmark-results/`. The checked-in
`benchmarks/results/fixture-v1` directory contains only public synthetic results.

Regenerate reports without an agent or API:

```bash
.venv/bin/python -m promptsieve.benchmark report \
  benchmark-results/fixture-v1/results.json --output benchmark-results/fixture-v1
```

Credible for the README now: the existence and design of this reproducible
harness, the tested integration contracts, and explicitly labeled synthetic
text-count observations linked to their complete report. **No real-world savings
percentage, agent success claim, remote latency improvement or money-saved claim
is supported yet.** After approved repeated live runs, display paired provider
usage reductions alongside success/regression rates, uncertainty, sample size,
model/settings, integration evidence and complete results. Billing savings need
separate billing evidence.

The [second review response](answer-quality-review-v3/README.md) covers logger-metadata
linking, repeated comparative performance measurements, portable provenance and
completed-empty-answer grading. Earlier eight-case observations are regression
evidence, not independent generalization evidence.
