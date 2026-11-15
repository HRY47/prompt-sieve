# Five-task real-agent pilot — stopped after the first pair

The approved pilot ran two Codex sessions and stopped when the enabled agent did
not invoke PromptSieve. Both JUnit repairs passed independent/public tests, but
no output was compressed. The other eight sessions were not started or retried.
See the [complete live report](live-results/report.md),
[JSON](live-results/results.json), [CSV](live-results/results.csv), and
[model-visible evidence](live-results/model-visible-evidence.json).
Do not resume or rerun this stopped experiment without new approval.

The sections below preserve the preparation protocol as historical context;
the original preparation report is archived in
[live-results/preparation-report.md](live-results/preparation-report.md).

The [issue #5 result](issue-5-pilot.md), [exact plan](plan.json),
[sanitized environment audit](readiness.json), and
[paired-state manifest](prepared.json) retain the reviewed setup. Preparation
itself did not authorize live sessions; the later explicit user approval did.
The prior 24-task fixture results remain unchanged.

## Scope

The requested experiment is **10 Codex sessions maximum**: five new tasks,
one baseline and one enabled attempt per task, zero harness retries. Model:
`gpt-6.1-terra`; reasoning: `medium`; normal/default speed; Codex CLI 0.169.0.
Both the model and effort appear in the local cached catalog. Model weights and
remote availability are not independently verified. No model substitution or
API-key fallback is permitted.

The authenticated route is existing ChatGPT Plus. **This is usage-limited, not
free unlimited execution. Maximum possible dollar/credit consumption is not
determinable from these checks.** Existing credits may be consumed after included
allowance. No purchases or automatic top-ups are authorized. `codex exec` has no
hard USD cap; a 180-second timeout per session bounds agent wall time to 30 minutes
for the complete pilot, not token usage or dollar cost. Codex has no enforced
turn cap in this plan. Remaining allowance/credits were not queried.

Windows Claude Code 2.1.241 reports Claude Pro authentication. PromptSieve is not
installed/enabled there, and the POSIX harness cannot directly execute the native
Windows setup. **Zero Claude sessions are in the approval scope.** A Linux Claude
setup or a separately validated Windows adapter is a follow-up requiring its own
concrete model, session and billing plan. No verified free local coding-agent
endpoint was found in the checked locations; no model was downloaded.

## Fresh tasks and grading

The task suite lives in `src/promptsieve/benchmark/pilot_tasks.py` and has five
new IDs. Four tasks execute real parameterized pytest cases, each with a specific
regression. They repair dependency scheduling, incremental UTF-8 line decoding,
transactional SQLite stock updates, and nested/namespaced JUnit parsing.
POSIX shell argument quoting is the short-output control.

Independent checks cover graph permutations/cycles, every split of Unicode
streams, rollback and outer-transaction state, XML status/duration edge cases,
and seeded adversarial quoting roundtrips. Original implementations must fail;
reference repairs must pass public and independent checks. A live agent must
modify only `subject.py`. Editing supplied tests, workload or tools fails grading.
The scorer independently reruns a trusted public-suite copy outside the agent
repository as well as the private checks; agent-reported test success is insufficient.

The pristine preview clones live in ignored
`benchmark-results/pilot-v1/prepared/TASK/{baseline,optimized}/repo`.
Their initial commits/files are identical, including local tool launchers.
Approval launches fresh clones from the same frozen definitions, rather than
reusing anything modified during inspection. Exact task/treatment prompts are
included under `rendered_prompts` in the plan. Task/arm order is seeded.

The enabled treatment uses `./tools/prompt-sieve run -- ...`; the baseline
passes output through even if this wrapper is called accidentally. Shell tools
refer to the pinned Python interpreter through an inherited task-specific
variable, and have been exercised through `bash -lc` to check PATH resets.
User/global PromptSieve was not installed or modified. Actual model-visible
compression still needs a live transcript; local installation or hook emission
alone is not sufficient evidence.

## Reproduce preparation without a model

Use the repository's existing virtual environment or install the pinned direct
dependencies in `benchmarks/requirements-local.txt`. The saved readiness file
records read-only local checks performed on 2026-11-14; recheck CLI version and
authentication if changing hosts. `codex --version` and `codex login status` do
not submit a task. Native Windows `claude --version`, `claude auth status`, and
`claude plugin list --json` were inspected with identity fields filtered out.
Do not paste raw authentication output or credential files into benchmark data.

```bash
.venv/bin/python -m pytest tests/test_benchmark_pilot.py -q -p no:cacheprovider
TIKTOKEN_CACHE_DIR=/tmp/promptsieve-benchmark-tiktoken \
  .venv/bin/python -m promptsieve.benchmark.pilot prepare \
  --output benchmark-results/pilot-reproduction \
  --workspace-root benchmark-results/pilot-reproduction-work/prepared \
  --readiness benchmarks/pilot-v1/readiness.json \
  --counter tiktoken:o200k_base
```

Preparation requires new output/workspace paths. It never constructs a live
agent command or binds credentials. It runs ten local deterministic wrapper
attempts, using known reference repairs to validate preservation and grading.
Its pass rate is **not** actual agent effectiveness. `o200k_base` counts are
local encoding counts, not a verified tokenizer mapping for GPT-6.1 Terra or
provider-reported usage. The output includes JSON/CSV and a Markdown report.

## Launch only after explicit approval

The reviewable plan is bound to task and source fingerprints. The launcher
requires the exact plan SHA, a separate acknowledgement of subscription and
possible existing-credit usage, and confirmation of the isolated environment.
It pins CLI/model/authentication, disables delegation, memories and web search,
and uses a separate temporary CLI configuration per attempt. An owner-only
credential copy outside the task repository is created **only after approval**,
is excluded from evidence, and is removed with the attempt. No credential is
placed in a preview repository or public export.

On the current host, repository/settings isolation is automatic; this does not
claim that a VM/container has been provisioned. Before confirming the environment,
verify that no personal global skills, plugins or unrelated host integrations
are exposed to the session. The Codex workspace sandbox restricts task writes.
No sandbox-bypass flag is used.

The [model-free host sandbox probe](sandbox-host.json) verified unchanged baseline
output, enabled compression, writable transport telemetry, and denied writes to
grader/authentication sentinels. The [nested-sandbox failure](sandbox-nested.json)
is retained as a negative result. Run the eventual pilot from standalone WSL or
an approved host command outside the enclosing Codex sandbox. The inner agent
still uses workspace-write with broad `/tmp`/`TMPDIR` writes disabled and only its
transport directory added. The launcher repeats this local probe before making
any model request. No model calls or credentials are used by the probe itself.

```bash
# Model-free; execute from the standalone WSL host, not another Codex sandbox.
.venv/bin/python -m promptsieve.benchmark.sandbox_probe
```

```bash
# DO NOT EXECUTE before the user approves this exact plan and usage uncertainty.
.venv/bin/python -m promptsieve.benchmark.pilot launch \
  --plan benchmarks/pilot-v1/plan.json \
  --approve-plan-sha SHA_FROM_REVIEWED_PLAN \
  --acknowledge-subscription-usage --isolated-host-confirmed \
  --output benchmark-results/pilot-v1/live \
  --evidence-dir benchmark-results/pilot-v1/live-evidence \
  --prices benchmarks/prices.example.json
```

The runner stops after a pair if provider input/output usage is unavailable or
if a long-output optimized task lacks model-visible compression. Ordinary task
failures remain results; they do not become successful optimizations. No retries
or extra experiments are automatic. Even a preflight/first-pair failure must be
retained, not replaced by a successful rerun without approval.

Actual reported input/output/cache/reasoning usage is separate from local text
counts and single-exposure request proxies. Missing categories are null. Runtime,
compressor pipeline overhead, objective success and regressions are recorded.
List-price API equivalents are estimates and cannot establish subscription money
saved. Five single pairs offer limited precision; do not make broad README
claims from a pilot. Future repeats need separate authorization.

Tool/terminal outcomes, changed source and independent failure diagnostics stay
in owner-only ignored evidence directories for both successes and failures.
Reasoning items and credentials are excluded. These private files may contain
tool logs and must not be committed or included in the public report. Only
sanitized counts, hashes, statuses and the public task definitions are exported.
Nothing is posted to GitHub by these scripts.
