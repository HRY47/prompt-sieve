# Issue #5 — Codex integration activation repair

**Outcome:** the offline delivery problem is repaired. No new live model session
or paid API call was made. Actual coding-agent effectiveness, provider usage
reductions, live hook activation and billing savings remain unverified.

## Root cause

The frozen pilot's common prompt required
`./tools/bench-tool -- ./tools/python workload.py` initially and after editing.
Its optimized prompt separately suggested `./tools/prompt-sieve run -- ...`.
`bench-tool` always invoked `probe passthrough`, including in the optimized
environment. Codex followed the required command twice in both sessions.
The production wrapper was available but never called. The skill was advisory
and was not installed for this explicit-wrapper condition. A global PATH
installation would not have changed that explicit relative command.

The [original evidence](../pilot-v1/live-results/model-visible-evidence.json)
and [stopped-pilot report](../pilot-v1/issue-5-pilot.md) show eligible unchanged
outputs with reason `disabled` and no compression footer. This diagnoses routing
and activation; it is not evidence that a compression algorithm failed.
The old pilot correctly stopped and its results remain unchanged.

## Implementation

- `integrations/run.py`: observes the production wrapper's actual original and
  emitted bytes, disposition, recovery path, exit status and timings through an
  optional in-process callback. No compression logic is copied or modified.
  The supplied environment is also used for child command lookup/execution.
- `integrations/codex_hook.py`: optional POSIX `PreToolUse` rewrite adapter and
  installer. Simple foreground pytest and cargo test/check commands are routed
  through a source-pinned wrapper. Other arguments are retained. Ambiguous shell
  syntax, exact reads, background/escalated commands and existing wrappers are
  skipped. Installation merges only its handler, is idempotent, rejects symlink
  destinations, preserves unrelated hooks and leaves trust settings alone.
- `cli.py`, `integrations/install.py`, bundled `SKILL.md`, root `README.md`:
  expose `install codex --with-hook` and `hook codex`, distinguish an advisory
  skill from interception, explain supported scope and verification, and avoid
  treating installation or pass-through fallback as compression.
- `benchmark/delivery.py`: both clones receive the same ordinary diagnostic
  launcher. The harness selects pass-through or the production wrapper. Missing
  protocol/condition/recorder configuration fails visibly. Exact raw bytes are
  saved before shortened output is delivered; storage fallback is recorded and
  rejected as activation. Command statuses, merged diagnostics and short/binary
  output are preserved.
- `benchmark/activation.py`, `corpus.py`, `harness.py`, `sandbox_probe.py`:
  add a separate versioned task/protocol, identical new prompts and seed states,
  baseline-byte verification, skip reasons and eligible-output fractions.
  Strict audit requires a full normalized emitted-output hash in the transcript;
  merely finding a footer cannot prove delivery. Unwrapped eligible output,
  absent telemetry, lost diagnostics, no compression and recovery failure fail
  activation. A failed task never counts as a successful optimization.
- `benchmark/activation_exec.py`: new approval/hash gate, durable two-session
  ledger, no replay, no retries or fallback, timeout/error/usage/billing guards,
  per-attempt validation and preservation of failures before stopping.
- `tests/test_codex_activation.py`, `benchmarks/activation-v2/*` and the benchmark
  guide: installation/routing/telemetry/transcript tests, setup, proposed plan,
  machine-readable evidence and this report. Global integration settings were
  not installed or changed; installation tests use disposable projects.

## Offline measurements

The real local pytest workload ran once before and once after a reference repair
in each condition. Both independent private and trusted public checks passed
after repair. A reference repair is not agent problem-solving evidence.

| Condition / diagnostic | Original bytes | Delivered bytes | Local original tokens | Local delivered tokens | Exit |
|---|---:|---:|---:|---:|---:|
| Baseline / failure | 10,894 | 10,894 | 2,628 | 2,628 | 1 |
| Baseline / repaired | 10,067 | 10,067 | 2,407 | 2,407 | 0 |
| Optimized / failure | 10,895 | 1,582 | 2,627 | 414 | 1 |
| Optimized / repaired | 10,068 | 660 | 2,406 | 171 | 0 |

These are **local `o200k_base` text-token counts**, not provider-reported tokens,
validated target-model counts, whole-request estimates or actual billing.
Delivered counts include the raw-log footer and exit-status annotation. Prompt
bytes are identical across arms. Small raw-count differences reflect temporary
paths and runtime log text. Do not infer exact request savings from this table.

Baseline bytes matched originals for 2/2 outputs. Optimized compression was
verified at the local process boundary for 2/2 eligible outputs (100%); diagnostics
survived and both original logs were byte-verified. Local delivered token totals
were 5,035 baseline versus 585 optimized, about 88.4% less tool text. This is
plumbing evidence only. There is one reused task, no model evaluation, no
population confidence interval, and no credible general effectiveness estimate.

Measured compression work totaled **28.87 ms** across the two optimized outputs;
measured delivery overhead totaled **29.01 ms**. Those timers cover capture,
compression, raw storage and footer assembly, excluding command time, process
startup/imports, local tokenizer work and telemetry serialization. Per-command
time is retained in JSON; concurrent test load and OS scheduling make these
single-sample timings unsuitable for a latency claim. Future real-session wall
time and sampled process resources are recorded separately by the harness.

The local Codex tool sandbox passed both conditions with protected writes denied,
exit 1 retained, and compressed versus unchanged output delivered as intended.
That validates the actual sandbox/launcher boundary without calling a model.
Synthetic Codex JSON tests exercise matching and stop logic; they are not actual
provider usage or proof of live model receipt.

The full-suite and focused test results are recorded in
[validation.json](validation.json). [offline-results.json](offline-results.json)
contains hashes, diagnostics, exit statuses, timings, independent checks and
tokenizer provenance; [CSV](offline-results.csv) contains per-output measurements.

## Negative results and integrity

[negative-results.json](negative-results.json) preserves preparation failures:
system Python lacked pytest, an initial check incorrectly required a passing
test name to survive, an unselected vocabulary cache caused two offline parser
tests to attempt a public vocabulary download, and the enclosing sandbox rejected
the nested app-server socket. Remedies used the existing virtual environment,
appropriate diagnostic checks, heuristic parser-test counts with an explicit
cached vocabulary for this report, and the standalone host sandbox probe.
No remote model was invoked in any of these cases. Deliberately missing, bypassed,
fallback and truncated/forged transcript cases fail the automated acceptance tests.

[integrity.json](integrity.json) records SHA-256 checks for **34 historical result
files** and **14 non-integration source files**. They match the initial snapshot.
The CLI's intended integration dispatch changes are recorded separately.
No core compression algorithm, previous task definition, frozen pilot result or
fixture result was changed. No credentials, private prompts or sensitive logs
are included in these new artifacts.

## Codex platform limits and next test

Current [Codex hook documentation](https://developers.openai.com/codex/hooks)
supports trusted `PreToolUse.updatedInput` command rewriting. Therefore automatic
activation is supported for a configured command scope without the agent choosing
a special wrapper. It is not universal interception: project trust, loaded hook
sources, foreground command support and fail-open errors matter. Codex does not
document Claude-style `updatedToolOutput` replacement. The optional hook's live
discovery/adoption remains untested; native Windows is outside this POSIX adapter.

The [exact two-session plan](README.md#proposed-live-execution--approval-required)
uses **Codex 0.169.0, gpt-6.1-terra, medium reasoning, baseline then optimized,
180 seconds each, zero retries, existing ChatGPT Plus only**. Model and medium
reasoning appear in the local cache, and the local subscription claim is Plus;
server availability is unverified. Each condition starts from the same isolated
seed and receives the same former-baseline prompt. Hooks and skills are excluded
from this controlled effectiveness test. A separate approval is needed for this
new plan; the old ten-session approval is not reused.

The test may consume allowance and existing credits. Its maximum monetary cost
cannot currently be determined. API fallback, purchases, top-ups, Claude,
publishing and GitHub mutations are excluded. Actual provider input/output/cache
metrics are mandatory; any future API-equivalent price calculation is an
explicit estimate and requires a documented dated cache-aware price snapshot.

Do not add real-agent token, cost or accuracy savings to the README from these
results. The supported claim today is that the local controlled delivery protocol
passes activation and safety checks. If the two live sessions verify compressed
transcript delivery and independent success, then expand to repeated held-out
tasks. Evaluate agent-selected skill adoption and automatic-hook adoption as
separate conditions. This activation check alone cannot justify broad performance
or cost claims.
