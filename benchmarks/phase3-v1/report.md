# Issue #5 — phase3-v1 preparation report

**Offline preparation passed. No live agent sessions were started or credits consumed.**

The prior activation-v2 result remains unchanged: one successful real-agent pair showed a 9.01% provider-reported input-plus-output reduction. It is not pooled into this new experiment.

## Proposed scope

Four remaining pilot-v1 tasks plus two newly authored holdouts, each evaluated in two paired trials: **24 Codex sessions**. Use **gpt-6.1-terra, medium reasoning, 180 seconds per session, zero retries**. Existing ChatGPT Plus authentication only, no API-key fallback, replacement model, purchases, top-ups or Claude. Maximum session wall time is **72 minutes**, plus local setup/grading. Token usage and maximum monetary cost cannot be bounded from the CLI time cap; allowance and existing credits may be consumed.

Each trial has three tasks with baseline first and three with optimized first. Task order is seeded/shuffled; every task reverses condition order in trial two. Both conditions receive identical instructions and clones of the same seed.

Plan SHA-256: `346d0f5e5ba627f1757cb536dfa06f5a6ecab9a7a2a3bc5e398db1e4f3669b39`.

## Measured offline results

These are reference repairs and local delivery checks, not model problem-solving trials. The original bugs fail the external checks and initial workload; reference repairs pass public and private checks.

| Task | Origin | Baseline valid reference completions | Optimized valid reference completions | Optimized eligible outputs / verified compressed |
|---|---|---:|---:|---:|
| phase3-byte-ranges | new holdout | 2/2 | 2/2 | 4 / 4 |
| phase3-compile-names | new holdout | 2/2 | 2/2 | 2 / 2 |
| pilot-dag-scheduler | unrun pilot-v1 | 2/2 | 2/2 | 4 / 4 |
| pilot-shell-quoting | unrun pilot-v1 | 2/2 | 2/2 | 0 / 0 |
| pilot-sqlite-batch | unrun pilot-v1 | 2/2 | 2/2 | 4 / 4 |
| pilot-stream-lines | unrun pilot-v1 | 2/2 | 2/2 | 4 / 4 |

All **24/24** reference attempts passed; **12/12** pairs have identical initial revisions/files and prompt hashes. Optimized compression was verified locally for **18/18 eligible diagnostic outputs**. All four control attempts delivered unchanged bytes. The two optimized initial compiler diagnostics were below the length gate and passed through, while longer post-repair pytest output compressed; no threshold or task was tuned to force compression.

The focused suite passed 16 tests. The full repository suite passed **484 tests, 27 skipped**. The actual Codex tool sandbox passed model-free protected-write/transport checks. The only new measured quantities are local diagnostic lengths/counts, delivery/compressor times, reference grading and sandbox behavior. Provider input/cache/output/total usage, actual-agent success, session-level token savings and billing remain **unavailable** for this phase.

## Reporting and negative evidence

[offline/report.md](offline/report.md), [offline/results.json](offline/results.json), [offline/summary.json](offline/summary.json), [offline/per-session.csv](offline/per-session.csv) and [offline/per-pair.csv](offline/per-pair.csv) show per-task, per-trial and aggregate results. Local diagnostic estimates are labeled separately from provider fields, which are null rather than zero.

[negative-cases.json](negative-cases.json) records explicit offline fault injections for absent telemetry, missing visible outputs, lost originals, storage fallback and eligible bypasses. These are rejected and never treated as successful compression. The report test also caught and fixed a partial-usage bootstrap bug; missing usage now suppresses the provider interval. No real-agent failure is invented from these tests.

Future reports retain wrong solutions, token increases, partial pairs, usage gaps and activation failures. A cheaper failed task never counts as a successful optimization. Wrong solutions without a safety/activation error complete the planned pair/trials without retry; safety, activation, usage, timeout and CLI/auth/billing errors stop before another session. All-scheduled totals stay null if incomplete. Coverage-limited observed-pair and both-successful-pair figures are separate.

## Uncertainty and limitations

A complete live run gets a paired task-cluster bootstrap interval (2,000 draws, seed 613), retaining both trials within each task cluster. Offline intervals are null. Six synthetic tasks and two model trials cannot support a representative real-world savings claim, and all-pass results cannot establish zero failure risk. Heldout-origin summaries are separate; the new tasks are now exposed evaluation data. Cache/order/service variability and differing agent actions remain confounders. The protocol tests controlled wrappers; it does not measure optional-hook/skill adoption.

All 109 snapshotted historical/private evidence and validated implementation files match their original hashes. No activation-v2 evidence, pilot-v1 results or core compression algorithms changed. [preservation.json](preservation.json) and [validation.json](validation.json) retain that evidence. Full synthetic workload logs stay in ignored `benchmark-results/phase3-v1/offline-final/private-evidence/`; public exports contain no credentials, private user prompts or sensitive logs.

## Approval required

The exact setup, scope, schedule, acceptance/stop rules and gated command are in [README.md](README.md) and [plan.json](plan.json). **No live run, expansion, push, release or issue closure has been performed.** New explicit approval of this 24-session plan, including the unknown monetary maximum, is required before execution.
