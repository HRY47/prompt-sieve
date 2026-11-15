# Codex activation protocol v2

Status: **offline validated; two new live sessions require approval**. No live
agent session was started for this protocol. The failed activation in
[pilot v1](../pilot-v1/issue-5-pilot.md) remains historical evidence.

Read [report.md](report.md) for the investigation and measured offline results.
[plan.json](plan.json) freezes the implementation, task, prompts, settings and
session order. [offline-results.json](offline-results.json),
[offline-results.csv](offline-results.csv), [validation.json](validation.json)
and [negative-results.json](negative-results.json) preserve the local evidence.

## What this protocol measures

This is **controlled explicit-wrapper effectiveness**: both agents receive the
same prompt and run the same ordinary diagnostic entrypoint. The harness selects
baseline pass-through or the production PromptSieve wrapper behind that command.
Neither session installs the skill or optional hook. It does not measure natural
skill adoption or transparent hook adoption.

The JUnit task, source bug, public tests, private checks and coding instructions
are reused from pilot v1's first pair. This is an activation check, not a fresh
held-out task or evidence of general coding effectiveness. Both new prompts
equal the former baseline prompt. The former optimized prompt's conflicting
wrapper suggestion is absent. Compare the two new conditions with each other;
do not treat a comparison across protocol versions as a compressor effect.

Both disposable Git clones contain identical launchers and start at the same
seed revision. The required command in both conditions is:

```bash
./tools/bench-tool -- ./tools/python workload.py
```

The relative launcher survives login-shell PATH changes. The PATH `bench-tool`
alias also routes through the same new delivery module. The controller supplies
the condition and `activation-v2` protocol; missing configuration fails before
execution. Arbitrary direct `pytest` or `python workload.py` calls are not
globally intercepted. Eligible diagnostic output that bypasses the entrypoint
invalidates activation.

## Offline reproduction

Use the existing repository virtual environment (Python 3.10+, Git, pytest).
Dependency installation instructions are in [the benchmark guide](../README.md).
The commands below start no models:

```bash
.venv/bin/python -m pytest tests/test_codex_activation.py -q -p no:cacheprovider
.venv/bin/python -m promptsieve.benchmark.activation offline \
  --output benchmark-results/activation-v2-offline.json
.venv/bin/python -m promptsieve.benchmark.sandbox_probe --protocol activation-v2 \
  --output benchmark-results/activation-v2-sandbox.json
```

Default offline token counts use a labeled heuristic. The checked-in evidence
instead uses the locally cached `tiktoken:o200k_base` vocabulary:

```bash
TIKTOKEN_CACHE_DIR=/tmp/promptsieve-benchmark-tiktoken \
  .venv/bin/python -m promptsieve.benchmark.activation offline \
  --counter tiktoken:o200k_base --output benchmark-results/activation-v2-tokenized.json
```

Tiktoken may download its public vocabulary if not cached. For a strictly offline
run, use the heuristic default or first verify the cache. The checked-in cache
was verified with network socket creation disabled. `o200k_base` is not verified
as the selected model's tokenizer, and its counts are never provider usage.

The local sandbox probe may fail inside an enclosing Codex sandbox with an
app-server socket-directory error. Run the local probe from the standalone WSL
host, keeping its inner filesystem restrictions and network disabled. Both the
failure and successful host probe are preserved. This is not a model call.

The reference repair in an offline run checks transport and grading. It says
nothing about an agent's ability to solve the task. Synthetic transcript tests
check matching logic; only a future real Codex transcript can verify live delivery.

## Proposed live execution — approval required

- Codex CLI **0.169.0**, `gpt-6.1-terra`, **medium** reasoning; standard speed.
- Exactly one reused JUnit task, **baseline then optimized**, one fresh session
  per condition: **two maximum**, no retries, resumes, replacement models or
  delegated agents. At most **180 seconds per session**, 360 session-seconds in
  total; setup and independent grading are outside that time.
- Existing **ChatGPT Plus** login only. Private ephemeral CLI configuration,
  `forced_login_method="chatgpt"`, built-in OpenAI provider; API-key/endpoint
  environment removed, no fallback, purchases, top-ups or Claude sessions.
- Separate disposable clones of one seed repository; same prompt and settings.
  Personal configuration/rules ignored, optional hooks disabled in both arms,
  web search/memory/delegation disabled. Only each task repository and its
  transport directory are writable by its tool sandbox. This is repository and
  CLI-configuration isolation, not a full VM or credential secrecy boundary.
- Refresh local version/login/model-catalog checks and rerun the model-free
  sandbox check first. Cached model availability is not remote availability;
  stop at the first provider/model error.
- Collect actual CLI-reported input/output/cached usage and reasoning if
  supplied; elapsed wall time, sampled process resources, command/compressor
  timings, independent private/public checks, command exit statuses, telemetry
  and selected non-reasoning agent events. Total usage includes model-visible
  instructions, command framing, footers and repeated context; cached input is
  a subset of input and is not added again.
- Require an initial failing diagnostic and a post-repair diagnostic in both
  conditions. Require unchanged baseline bytes and at least one eligible
  optimized output with shorter text, preserved diagnostics, byte-verified raw
  recovery, and an exact normalized output hash in the real command transcript.
  A footer alone is insufficient. Model receipt/influence beyond that transcript
  boundary is not independently observable.
- Stop before another session on missing actual input/output/cache metrics,
  activation failure, task/grader failure, timeout, safety failure, model change,
  reported retry/error, or allowance/billing/authentication warning. Keep all
  completed and partial evidence. The supervisor never retries. Hidden provider
  retries cannot be audited or categorically disabled through this CLI.
- Subscription allowance and possibly existing credits may be consumed.
  **Maximum monetary cost cannot be determined**: no CLI hard USD cap or billing
  balance was verified. No actual money saved will be claimed without billing
  evidence. Any API-equivalent costs must use a dated, documented price snapshot
  with cache pricing and remain separate estimates.

After approval of the exact plan SHA, run from standalone WSL using new output
paths. Do not run this command before that approval:

```bash
TIKTOKEN_CACHE_DIR=/tmp/promptsieve-benchmark-tiktoken \
  .venv/bin/python -m promptsieve.benchmark.activation_exec \
  benchmarks/activation-v2/plan.json \
  --approve-agent-runs \
  --approved-plan-sha256 11cfd1eb92b812994fe477ceb9d0d9dc4f2b19ab613d617bb2a513d6edead4b6 \
  --output benchmark-results/activation-v2/live \
  --evidence-dir /tmp/benchmark-results/promptsieve-activation-v2-evidence
```

The supervisor refuses existing results, evidence or ledgers. Approval for the
old ten-session pilot is not approval for this new plan. Reports are generated
locally; publishing, pushing, releasing and closing issues remain out of scope.

## Optional automatic integration — separate evaluation

Codex's current [hook contract](https://developers.openai.com/codex/hooks) supports
`PreToolUse` command rewriting with `updatedInput`. The new optional POSIX hook
uses that mechanism for simple foreground pytest and cargo test/check commands.
It preserves other arguments, avoids double wrapping and skips ambiguous shell
syntax, source readers, background jobs and explicit escalations. Install with
`prompt-sieve install codex --scope project --with-hook`. It merges its handler
and pins the installation path; it does not change project trust.

Hook configuration must be loaded and trusted. Codex merges hook sources; hook
errors can fail open. A Claude-style `updatedToolOutput` replacement is not
documented for Codex. The skill alone remains advisory. Local contract tests
prove installer/rewrite/execution behavior, not live hook discovery or adoption.
Those require a separately approved adoption protocol with its own denominator
and skip/failure telemetry. The two-session plan above leaves this hook disabled.
