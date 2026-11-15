# Phase3-v1 — repeated paired Codex benchmark

**Prepared for offline validation; no live run is authorized.** The earlier
[activation-v2 live results](../activation-v2/live-results/report.md), including
the observed 9.01% usage reduction, are preserved and are not pooled into this
experiment. No activation-v2 artifact or validated delivery code is edited.

This phase measures controlled explicit-wrapper effectiveness. Skill selection
and automatic-hook adoption remain separate questions.

## Corpus and objective correctness

| Task | Provenance | Workload and independently checked outcome |
|---|---|---|
| `pilot-dag-scheduler` | Unrun pilot-v1 task | Lexicographically minimal dependency order; duplicate edges, dependency-only nodes and cycles; private exhaustive permutation oracle. |
| `pilot-stream-lines` | Unrun pilot-v1 task | Incremental UTF-8 and CRLF across arbitrary chunks; empty/final lines and invalid bytes; private split-position enumeration. |
| `pilot-sqlite-batch` | Unrun pilot-v1 task | Atomic batch rollback, unknown products, intermediate negatives and outer-transaction preservation in real SQLite. |
| `pilot-shell-quoting` | Unrun pilot-v1 task; short control | Exact POSIX argv roundtrip for empty/Unicode/metacharacter strings; private generated cases; output must remain unchanged. |
| `phase3-byte-ranges` | New holdout | Single byte-range parser: clipping, open ends/suffixes and malformed/unsatisfiable ranges; private expected-position enumeration. |
| `phase3-compile-names` | New holdout | Real compilation of 120 modules and a broken subject, then Unicode casefold deduplication; private quadratic oracle, iterable and type checks. |

The four pilot task specifications/checks are unchanged. The two new tasks were
authored before their first compression replay and were not used in prior agent
evaluations or safeguard design. Their corpus definitions were not adjusted in
response to compression results. They are now exposed synthetic evaluation data,
not a secret external field sample. Their results are reported separately by
origin as well as together. No compressor algorithm, threshold or safeguard is
tuned in this phase.

Each task starts broken. A real workload produces the initial diagnostic; public
and private checks must fail before the offline reference repair and pass after
it. Reference repairs/private checkers remain outside agent repositories. The
grader compiles current subject bytes directly, locks immutable task files, and
runs a trusted public-test copy outside the repository. Both public and private
results are retained. The long pytest workloads execute 121 cases; the short
control executes five. Compiler logs are real compileall output, not printed
imitations of compiler messages.

## Proposed live scope — requires new approval

- **24 sessions:** six tasks × baseline/optimized × two paired trials. There are
  no automatic retries, resumes, replacement models or automatic expansion.
- **Codex CLI 0.169.0**, **gpt-6.1-terra**, **medium** reasoning, default/standard
  speed; same interpreter, dependencies, locale, environment and comparable
  generation settings in both conditions. Temperature/model sampling seed are
  unavailable and recorded as null. The randomization seed is a schedule seed,
  not a promise of deterministic generation.
- **180 seconds per session**, at most **4,320 model-session seconds (72 minutes)**.
  Local setup, sandbox preflight and independent grading are additional time.
  There is no verified CLI hard token or USD cap; tokens cannot be bounded from
  wall time alone.
- Existing **ChatGPT Plus authentication only**, with ephemeral CLI settings/auth
  copies, built-in OpenAI provider, user config/rules ignored, hooks, skill loading,
  web search, memory and delegated agents disabled. No API-key/endpoint fallback,
  purchases, top-ups or Claude sessions. Subscription allowance and existing
  credits may be consumed. **Maximum monetary cost remains undetermined.**
- Local CLI/login/Plus-claim/model-catalog checks and a model-free sandbox check
  run before the first session. A cache listing does not prove remote model
  availability. A model/provider error stops the experiment without substitution.
- One seed repository per pair, then separate disposable clones for each arm.
  Prompt bytes and initial file/revision hashes must match. Only the task repo
  and transport directory are writable by agent tools. This is repository and
  CLI-configuration isolation, not a VM or a credential confidentiality boundary.
- Task order is shuffled with seed **613** in each trial. Each trial has three
  baseline-first and three optimized-first tasks. Every task reverses its arm
  order on its second trial. Both trials/schedule are frozen before live results.

## Delivery, activation and stop rules

Both conditions receive exactly the same task instructions and command:

```bash
./tools/bench-tool -- ./tools/python workload.py
```

The unchanged activation-v2 launcher and `benchmark.delivery` module select
pass-through or the production wrapper from the controller's condition. The
low-level delivery protocol remains named `activation-v2`; the outer experiment,
schedule, approval, ledger and results are independently versioned `phase3-v1`.
The PATH alias also uses this route. No voluntary special-command selection is
required, and arbitrary other diagnostics are not automatically intercepted.

The new audit checks exact emitted bytes against all Codex command-result outputs,
including otherwise unrecorded eligible diagnostic bypasses. A footer alone is
insufficient. It verifies initial task-specific diagnostic markers, exit codes,
successful-rerun summaries, stored originals and compression including footer
overhead. Eligibility is assessed before compression. Large source readers are
exempt from diagnostic interception; short/unsupported ordinary outputs are
reported as skipped. The short control requires verified unchanged delivery and
no eligible output; absence of compression is its expected outcome.

An ordinary wrong solution remains a failed task; finish its pair and retain
subsequent planned trials without retrying it. Token reductions in a failed task
never count as successful optimizations. **Stop before another session** on
missing provider input/output/cache usage, missing or failed activation,
unrecoverable output/storage fallback, immutable-file/config/authentication safety
failure, timeout, CLI/provider/model error, reported retry or unexpected stderr,
including billing/allowance warnings. The known temporary CODEX_HOME helper-alias
warning is explicitly retained/allowed because relative launchers do not use it.
The supervisor cannot audit hidden server-side retries; it never relaunches and
kills the process group at the first reported retry/error or timeout.

Every completed/partial record and private evidence backup is written before
continuing. Unstarted conditions remain explicit missing slots. Output directories
and ledgers cannot be replayed or overwritten. No partial campaign is automatically
resumed or filled in.

## Measurements and reporting

Collect the actual `codex.turn.completed.usage` input, cached-input, output,
reasoning/cache-write fields when present. Total is reported input + output;
cached input and reasoning are not added again. Missing fields are null, not
estimated. Record full session/runtime and independent grading separately,
compressor/delivery timers, local CPU/RSS proxies, task checks, activation and
all skip/failure reasons. Guard ledger wall time is separate from harness time.

Local diagnostic counts include compression footers and are reported separately.
Offline replay uses a labeled heuristic. The proposed live plan uses the cached
`o200k_base` tokenizer; its mapping to gpt-6.1-terra is unverified. Neither count
is substituted for actual provider usage or used to calculate request savings.
Actual usage includes instructions, metadata, repeated context and footers.
No money-saved claim is made on a subscription. Billing evidence and a documented
dated cache-aware price snapshot would be required for monetary/API-equivalent
calculations; no such calculation is included in this plan.

Reports contain all 12 scheduled pairs and 24 slots, per-task/per-trial JSON/CSV,
origin-specific summaries, all-observed and both-successful-pair usage, accuracy
regressions, token increases, missing usage and activation evidence. All-scheduled
totals/savings stay null if a slot/required metric is missing; observed-complete-pair
figures are labeled coverage-limited. A failed optimized run cannot become a
successful optimization just by using fewer tokens.

For a complete real-agent campaign, 95% percentile intervals use 2,000 paired
task-cluster bootstrap draws (seed 613), retaining both repeats/arms together.
Provider intervals are unavailable if required usage is missing. Offline intervals
are null. Six constructed tasks and two trials offer limited precision and no
representative-population estimate; all-pass results do not prove zero failure
risk. Cache warming, fixed trial timing, service load and agent trajectories
remain confounders despite balancing order.

## Reproduce without models

Use the existing `.venv` and dependencies pinned in
[requirements-local.txt](../requirements-local.txt). No download is needed with
the prepared environment. The following commands start no agents:

```bash
.venv/bin/python -m pytest tests/test_benchmark_phase3.py -q -p no:cacheprovider
.venv/bin/python -m promptsieve.benchmark.phase3 offline \
  --plan benchmarks/phase3-v1/plan.json \
  --output benchmark-results/phase3-v1/reproduction
```

Use a new output path. The snapshot manifest binds this workspace's existing
historical/private evidence to the plan. On another host, supply the preserved
data or prepare a new manifest and plan; do not relax integrity checks to reuse
this approval hash. Implementation/environment changes also require a new plan.
For strictly offline token counting use the default heuristic; tiktoken may fetch
its public vocabulary if absent. Live execution must explicitly select the already
verified local cache; it does not call a token-count API.

The model-free Codex sandbox probe is also run from standalone WSL with its inner
filesystem restrictions and network disabled. Running it inside an enclosing
Codex sandbox can fail at app-server startup. This is separate from a model call.

## Approval gate

[plan.json](plan.json) contains the exact model, schedule, environment and approval
scope. [preservation.json](preservation.json) records the prior evidence/transport
hashes. [offline/report.md](offline/report.md), [offline/summary.json](offline/summary.json),
[offline/per-session.csv](offline/per-session.csv), [negative-cases.json](negative-cases.json)
and [validation.json](validation.json) are offline preparation evidence.

Only after explicit approval of the exact plan SHA may the gated command below
be run. The reviewed plan SHA-256 is `346d0f5e5ba627f1757cb536dfa06f5a6ecab9a7a2a3bc5e398db1e4f3669b39`:

```bash
TIKTOKEN_CACHE_DIR=/tmp/promptsieve-benchmark-tiktoken \
  .venv/bin/python -m promptsieve.benchmark.phase3 run \
  --plan benchmarks/phase3-v1/plan.json \
  --approve-agent-runs --approved-plan-sha256 346d0f5e5ba627f1757cb536dfa06f5a6ecab9a7a2a3bc5e398db1e4f3669b39 \
  --output benchmark-results/phase3-v1/live
```

Approval of any earlier pilot does not authorize this command. No live session,
API credit use, push, release or issue closure is performed during preparation.
