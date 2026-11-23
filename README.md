# PromptSieve: experimental token-aware prompt and log compression

PromptSieve builds smaller versions of text,
counts them with a selected counter, and selects the smallest candidate that
passes its checks. Core strategies work without dependencies. Translation and
model-based pruning are experimental.

**Status: experimental alpha.** The dependable part is log/test-output
compression in the default fast mode. LLMLingua pruning and translation are
research features. See [What the evidence shows](#what-the-evidence-shows)
before relying on any number in this repository.

**Preservation checks are filters, not proof of equivalent meaning.** Use raw
source for editing, configuration, audit trails, and decisions requiring every
line. See [the independent review](review/REVIEW.md) for measured results and
integration limits. Phase 3 adds a conservative fast default, process-isolated
optimization deadlines, a bounded private result cache, and a 120-case local
benchmark. The Persian regression was triggered even by removing one space;
that normalization change is fixed. Experimental ML still requires task-specific
validation. General answer preservation and target-model memory savings remain
unproven.

## Install

The Python distribution and CLI are named `prompt-sieve`; the import package is
`promptsieve`. The Claude Code skill is also named `prompt-sieve`.

Requires Python 3.10+ (3.9 reached end of life in October 2025). The offline
test suite has been run locally on Python 3.10 and 3.13; real optional-model
testing ran on WSL/Python 3.12. CI covers Python 3.10, 3.12 and 3.13 on Ubuntu
24.04 and Python 3.13 on Windows. Use Python 3.11 or 3.12 for optional ML
backends until their dependency stacks have been verified on your platform.

```bash
git clone https://github.com/HRY47/prompt-sieve.git
cd prompt-sieve
python -m venv .venv
# Linux/macOS:
source .venv/bin/activate
# Windows PowerShell instead:
# .\.venv\Scripts\Activate.ps1
python -m pip install .
prompt-sieve --help
prompt-sieve doctor
python -c "from promptsieve import optimize"
# For development and the optional OpenAI tokenizer/backend:
python -m pip install -e '.[openai,dev]'
pytest -v
```

Extras:

| Extra | Provides |
|---|---|
| `openai` | tiktoken text counter and OpenAI benchmark SDK |
| `anthropic` | Anthropic request counter and benchmark SDK |
| `hf` | Hugging Face tokenizer adapters |
| `lingua` | LLMLingua-2 and Transformers 4.x |
| `argos` | Argos translation; language packs installed separately |
| `nllb` | NLLB translation using Transformers 4.x, torch, SentencePiece |
| `dev` | pytest |
| `all` | all optional integrations above |

```bash
python -m pip install -e '.[openai,argos,dev]'
prompt-sieve setup-languages fa zh ja  # installs both directions; requires downloads
```

First-use tokenizer/model downloads require network access. Dependencies have
version ranges, not a reproducible ML lockfile. A successful `doctor` import
check does not establish model inference, API access, or installed language packs.

## Fast defaults, deadlines, and recoverable originals

The CLI defaults to `--mode fast`: normalization and detected log compression,
with no implicit ML inference. Cosmetic normalization that saves less than
`--min-savings` is declined in every mode unless you explicitly request
`-s normalize`, because whitespace-only edits changed a model's answer in the
Phase 3 evidence. Note that the CLI applies fast-mode cost gates even to
`-s lingua`; pass `--mode full` to run it on short prompts. `--mode balanced` can additionally try
LLMLingua for large `auto` inputs. Cost-gated ML requires at least 1,024 source
tokens and an optimistic 256-token reduction, configurable with
`--ml-min-tokens` and `--ml-min-saved-tokens`. These thresholds are a policy,
not a prediction of latency payback. Accepted rule savings short-circuit ML.
Translation backends load only after the cost gate.

```bash
prompt-sieve compress examples/pytest_run.log --mode fast --timeout 5 -o compact.log
# Explicit experiments bypass cost gates, with preservation checks still active:
prompt-sieve experiment examples/prompt.md -l fa,zh,ja --mode full
prompt-sieve compress prompt.md -s lingua --mode full --timeout 10
```

The Python API selects fast mode for ordinary `auto`/rule calls. For backward
compatibility, explicitly requesting `lingua` or translation without `mode`
selects full mode; pass `mode='fast'` to apply cost gates to those requests too.
Full mode bypasses cost gates, **not preservation checks**. Mixed-script prose
and recognized unit/math contexts skip LLMLingua by default even in full mode:
unchanged factual paragraphs can still produce wrong answers after surrounding
context changes. `--allow-mixed-lingua` / `--allow-sensitive-lingua` (Python:
`allow_mixed_lingua=True`, `allow_sensitive_lingua=True`) are research overrides
and can reproduce unsafe behavior. The primitive compressor remains available.

`--timeout SECONDS` / `timeout_seconds=SECONDS` runs optimization in a spawned
worker, avoiding a fork of live torch/OpenMP state. The worker is terminated on
timeout; WSL process groups are cleaned up. The exact original is returned,
with `timed_out=True` and a warning. Counts are `null` if counting did not finish;
no estimate is silently substituted. An original not verified within
`max_tokens` is marked unaccepted; Python callers must not send it without
checking, and the CLI writes nothing (no stdout, no `-o` file) and exits
nonzero, as it already did without a deadline. Deadlines include worker startup
and counting; OS scheduling, serialization and cleanup add overhead, so this is
not a hard real-time guarantee. Slow/non-picklable custom adapters may fall back.
CLI argument/counter preparation and imports before the API call are outside its
timer. Spawned workers have cold model caches and can consume the budget loading
models. Use a main guard in scripts that call the timed Python API.

`result.original_text` keeps an independent source snapshot even if the caller
edits candidate objects. JSON includes it only with `include_text=True`.
The CLI refuses to overwrite its source file, including resolved aliases, and
writes `-o` files byte for byte (no newline translation). When `compress -`
shortens piped input with a lossy strategy, the input exists nowhere else, so
it is first saved privately, like `run` output, and the path is printed on
stderr (even with `-q`; `original_saved_to` with `--json`). If it cannot be
saved, the input is written unshortened. `--no-save` opts out.

Failures fall back instead of losing text. A strategy that raises becomes a
rejected candidate with a warning naming only the exception class, and the
other candidates still compete. Any other failure inside optimization returns
the exact original with a warning, as a timed-out run does. Invalid settings
and an unmet `max_tokens` still raise `UsageError`. `prompt-sieve run` prints
the command's exact output, with its exit status, if compression fails.

The process-local result cache defaults to 128 entries, 8 MiB of serialized
values, and a 300-second TTL; entry caps also bound key/metadata overhead. It
uses LRU eviction and defensive result copies, and writes no prompts to disk.
It caches deterministic local rule results, including counter identity, input,
and all optimization settings. Loaded HF tokenizer instances have separate
identities. Custom counters must provide a stable, versioned `cache_key()` to
opt in. ML/translation results, opaque/remote counters, timed runs, failures,
and timeouts bypass this cache. Changing settings, namespace, tokenizer instance,
TTL expiry, or `clear()` invalidates results. This does not bound upstream model
or tokenizer caches.

```python
from promptsieve import optimize, get_counter, OptimizationCache
cache = OptimizationCache(max_entries=64, max_bytes=4 * 1024 * 1024,
                          ttl_seconds=120)
result = optimize(text, counter=get_counter('openai:gpt-4o'),
                  mode='fast', cache=cache, cache_namespace='my-app-v1')
assert result.original_text == text
# cache=False disables result caching; cache.clear() removes retained prompts.
```

## Strategies and acceptance

| Strategy | Behavior | Limits |
|---|---|---|
| `normalize` | Removes terminal escapes, normalizes CRLF, cleans some trailing whitespace (never after a line-ending backslash, where it changes a shell command) and repeated blank lines | Formatting changes; fenced/structured content is protected; general CR updates are retained |
| `logs` | Removes recognized passing tests/install progress, collapses repeated nondiagnostic lines, focuses long logs around recognized diagnostics. Text before the first and after the last recognized log line (your instructions or question) is kept verbatim and verified. Diagnostics (including exception names such as `KeyError`) and echoed commands (`$ cmd`, `set -x` `+ cmd`) are kept; tracebacks are recognized behind CI timestamps and `docker compose` prefixes. Message identifiers and explicit correlation fields retain connected bindings, including qualified/prefixed names, long hexadecimal IDs and labeled numeric IDs. Recognized logger/thread fields are metadata rather than identity links; no frequency cutoff removes meaningful application identities. Surrounding user prose does not seed these links. Ordinary wording such as `previous error` does not force fallback. Kept lines are verified to be verbatim and in order: notes such as `... [previous line repeated 4 more times]` are separate lines, never appended to a command or error. Long logs with no recognized diagnostic or summary are not truncated | Lossy: implicit historical dependencies, logger-only state bindings, unrecognized identifiers and bare numbers can still be missed; unrecognized layouts can over-retain; lines that merely *look* like log output can be omitted; default keeps all Java frames |
| `lingua` | Local LLMLingua-2 word pruning; skips protected segments and asks the model to retain digits and critical words | Local model required; critical item gate can reject damaged output |
| `translate:XX` (Python API), `-l XX` (CLI) | Local prose translation with protected literals and a round-trip check | Experimental; back-translation does not prove correctness |
| `mixed-per-paragraph` | Tries languages independently per unstructured paragraph | May lose terminology consistency and context across paragraphs |

`auto` tries logs only if the input resembles a log; normalization is always
considered. It does not automatically enable ML or translation.

Lossy candidates must save at least `--min-savings` (default 0.10). Translation
counts the final text including `(Answer in English.)` before acceptance. Its
checks require protected literals/numbers, round-trip character similarity, and
critical words/items in the back-translation. Argos translates the prose between
literal spans because its models can damage placeholders; fragmented context
can lower translation quality. NLLB retains the placeholder path. `--no-roundtrip` produces only
rejected translation experiments. `--min-preservation` can explicitly relax
critical-item retention; keep its default 1.0 for normal use.

The character score is a simplified, case-insensitive chrF-like metric, not
standardized SacreBLEU chrF. Its default threshold has not been quality-calibrated.

Negated clauses, recognized number/unit associations and elementary math
expressions also have conservative same-language checks. Numbers with
signs/exponents, code fences, inline code, recognized paths, URLs,
quoted literals, and identifiers are checked. Recognition is pattern-based;
this is not a parser for every language or document type. Lists, headings,
tables, block quotes and indented code are conservatively left untranslated.
No check guarantees that subjects, units, ordering or intent are preserved.

If no smaller acceptable candidate exists, the original is returned.
`--max-tokens N` fails when no accepted text fits N. This limit applies to the
counter's scope; callers must count their final serialized request, including
system messages, tools and application wrappers, before sending it.

## Token counters

| Spec | Count scope |
|---|---|
| `tiktoken:o200k_base` (default attempt) | Exact encoded text length under this encoding |
| `openai:gpt-4o` | Text encoding selected by tiktoken's model registry; unknown models fail |
| `hf:Qwen/Qwen2.5-7B-Instruct` | Encoded text without special tokens; excludes chat template overhead |
| `anthropic:MODEL` | Remote single-user Messages request count, including API overhead; sends text to Anthropic |
| `heuristic` | **Rough estimate**, script-aware character ratios; unsuitable for enforcing a real model context limit |

The default falls back to a visibly named heuristic counter with a warning if
tiktoken cannot load. Specify `-c` explicitly to require a real tokenizer and
fail instead of estimating. These counts are not interchangeable. OpenAI/HF
text counts exclude chat protocol overhead; Anthropic counts a request.

## Commands

```bash
prompt-sieve run -- pytest -q          # keeps pytest's exit status; saves the full log
pytest 2>&1 | prompt-sieve compress - -q   # saves the full input when shortened; stderr names the file
# Bash: use `set -o pipefail` if the test exit status must propagate.
prompt-sieve compress examples/pytest_run.log -s logs -o compact.log
prompt-sieve count examples/prompt.md -c tiktoken:o200k_base -c heuristic
prompt-sieve compress examples/prompt.md -s lingua --mode full --rate 0.5
prompt-sieve experiment examples/prompt.md -l fa,zh,ja --per-segment --show-text
```

Text files must be UTF-8; malformed bytes are rejected. `-` reads stdin.
`compress --json` writes metadata to stderr and optimized text to stdout.
`experiment --json --show-text` deliberately includes input-derived text.

```python
from promptsieve import optimize, get_counter
result = optimize(text, counter=get_counter('openai:gpt-4o'),
                  strategies=['logs'], max_tokens=4000)
print(result.best.text)
```

## Benchmark correctness separately from agreement

```jsonl
{"id":"arithmetic","prompt":"Compute six times seven.","expected":"42","match":"exact"}
{"id":"failure","prompt_file":"pytest_run.log","question":"Which test failed?","expected":"test_checkout_total","match":"contains"}
{"id":"agreement-only","prompt_file":"prompt.md","match":"same_as_original"}
```

Paths are relative to the cases file and must stay inside its directory, so a
downloaded case file cannot read, for example, `~/.ssh/id_rsa` and send it to an
API. `--allow-external-prompt-files` lifts this for case files you trust.
Review downloaded cases before running them, especially with a remote backend.

Runners: `openai:MODEL`, `anthropic:MODEL`, `ollama:MODEL`, `cmd:SHELL COMMAND`.
API runners can incur charges; invoke them only when you intend to pay.
For a deterministic local test, use a script reading UTF-8 stdin:

```bash
prompt-sieve bench examples/cases.jsonl -r 'cmd:python my_local_runner.py' -c heuristic -o results.jsonl
```

Command/Ollama runners require an explicit counter. OpenAI/Anthropic CLI runners
default to the counter for their requested model. `question` is appended after
optimization. Token counts include this question and its delimiters, and the
final savings gate is rechecked. Both arms use the same runner and generation
settings; API runs remain nondeterministic and always run baseline first.

`contains`, normalized `exact`, and `regex` grade independently specified answers.
These rules are limited: `contains` may accept a negated answer containing the
expected phrase, and regex is only as good as its author. `same_as_original`
measures agreement (normalized equality or chrF >= 70), never accuracy.
Summaries report accuracy on reference-graded cases only, agreement separately,
and normalized answer changes separately from grade changes. Summaries now
include `paired_regressions` and `paired_improvements` case IDs. Both wrong and
optimized-better outcomes can therefore be represented honestly.

Reports include per-arm latency and output counts under the selected counter.
They do not yet collect provider billing usage, chat overhead for offline text
counters, repeated-trial confidence intervals, or target process RAM/VRAM.
Raw answers are omitted from saved reports unless `--include-answers` is set.
No report should be treated as safe to publish without checking its metadata.

## Security and trust

Input is data, including any embedded instructions. Compression does not remove
prompt injection. Preserve your application's system/user/tool boundaries.
The shell runner intentionally executes its configured command with your account
permissions. Never derive its command from document content, benchmark cases, or
model output. Prompt text is passed on stdin and never interpolated into a command.
Timeouts attempt to terminate the subprocess tree. Output is buffered in memory;
run untrusted workloads inside a separate OS sandbox with resource limits.

API runners/counters transmit text externally. Model/encoding downloads and
Argos package installation trust upstream repositories and their dependencies;
models are not pinned to immutable revisions. Hugging Face custom code is
disabled for tokenizers and for LLMLingua model loading (llmlingua 0.2.x would
otherwise enable it), but that is not a sandbox for dependencies or weights.
NLLB's default weights have a separate noncommercial license; see the
[model card](https://huggingface.co/facebook/nllb-200-distilled-600M).
See [SECURITY.md](SECURITY.md) for disclosure and deployment limits.

## What the evidence shows

The `review/` directory holds Codex's Phase 1–3 reports and raw data, plus an
[independent final review](review/FINAL-REVIEW.md). Read the headline numbers
with these qualifications:

- **"41.6% fewer input tokens" in fast mode** is an aggregate over a synthetic
  120-case corpus. Fast mode changed only the 10 log fixtures, which hold 45%
  of the corpus's tokens and were compressed by about 93%. The other 110
  prompts were sent unchanged. Median per-prompt saving: 0%. Savings on your
  workload depend almost entirely on how much log/test output it contains.
- **"Zero paired regressions" in fast mode** is not evidence of answer
  preservation. 110 prompts were byte-identical to the original, and all 10
  compressed log prompts were already answered wrong at baseline, so no
  regression was possible. Under the strict exact-match scorer the model's
  compressed-log answers (`tests/test_api.py::test_failure_0` for an expected
  `test_failure_0`) also scored as wrong, which likely hides an improvement.
- The final 720-arm replay reused recorded answers for identical inputs; no
  fresh generations were run for it. The guards were tuned on the same corpus.
  This is in-sample verification with one 0.5B model, not held-out validation.
- Optimizer timings and the 97 MiB RSS figure measure the optimizer alone.
  No target-model RAM/VRAM saving has been measured.

## Resources and measurements

Reports and benchmark evidence in `review/` are historical records. They retain
the package names, commands, paths, and measured output from their original runs.
Current commands and imports use the names documented above.

Fewer tokens may reduce dynamic KV-cache allocation for some local runtimes.
Weights do not shrink. Reserved caches, batching and runtime allocation policies
can prevent observable RAM/VRAM savings. Compression and translation themselves
consume CPU memory and time. No proportional memory saving is guaranteed.

[review/measurements.json](review/measurements.json) retains the historical
Windows estimates and adds a separate `phase2` section with real WSL tokenizer,
translation, LLMLingua, RAM, and independently graded Qwen results. The raw
`review/phase2-*.json` files distinguish accepted results from rejected model
output. See the current review for the answer regression and latency overhead.
Reproduce the historical rule measurements with:

```bash
python scripts/review_measurements.py
```

Reproduce the real local measurements (downloads model files on first use):

```bash
OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 python scripts/phase2_measurements.py tokenizers
OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 python scripts/phase2_measurements.py translation
OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 python scripts/phase2_measurements.py lingua
OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 python scripts/phase2_measurements.py benchmark
# Current Phase 3 evidence (cached local models; no paid API):
OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 python scripts/phase3_ablation.py
OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 python scripts/phase3_deadlines.py
OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 python scripts/phase3_benchmark.py
```

## Paired coding workload benchmark (v0.2)

A reproducible [24-task benchmark framework](benchmarks/README.md) compares
Claude Code hooks and Codex wrapper/skill conditions in disposable Git
repositories. It exports JSON, CSV and Markdown, separates reported provider
usage from text counts and request estimates, and checks task correctness
independently. Actual agent runs require explicit approval.

The [local fixture report](benchmarks/results/fixture-v1/report.md) validates
integration output and measurement plumbing. It does not establish real-world
agent token savings, task success, remote latency improvements or money saved.

## Tests and real integrations

```bash
python -m pip install -e '.[dev]'
pytest -v  # offline unit/contract tests; integration tests skip explicitly
# Bash; PowerShell uses $env:NAME='1' before invoking pytest:
PROMPTSIEVE_TEST_TOKENIZERS=1 pytest tests/test_integrations.py -k tiktoken -v
PROMPTSIEVE_TEST_ARGOS=1 pytest tests/test_integrations.py -k argos -v
PROMPTSIEVE_TEST_LINGUA=1 pytest tests/test_integrations.py -k lingua -v
PROMPTSIEVE_TEST_HF=1 pytest tests/test_integrations.py -k real_hf -v
PROMPTSIEVE_TEST_NLLB=1 pytest tests/test_integrations.py -k nllb -v
PROMPTSIEVE_TEST_PHASE3_MODEL=1 pytest tests/test_phase3_integrations.py -k persian -v
```

Install the relevant extras and language packs first. Explicitly enabled
integrations fail if their dependencies are missing. Integration smoke tests do
not establish semantic quality. No CI job calls paid APIs.

## Use with Claude Code and Codex

### Claude Code (plugin, no pip needed)

In Claude Code, run:

```
/plugin marketplace add HRY47/prompt-sieve
/plugin install prompt-sieve@prompt-sieve
```

Then restart Claude Code, or run `/reload-plugins`. The same works from a terminal with
`claude plugin marketplace add HRY47/prompt-sieve` and
`claude plugin install prompt-sieve@prompt-sieve`. Requires Python 3.10+ on
`PATH`.

The plugin adds three things:

- **Automatic compression.** A `PostToolUse` hook shortens large, log-like Bash
  output (test runs, builds, installs) before Claude reads it. Errors, failures,
  tracebacks, summaries and any text around the log are kept. The command has
  already run, and its exit status is unchanged; only what Claude sees changes.
- **The `prompt-sieve` command** on Claude's Bash `PATH`, using the copy bundled
  with the plugin.
- **The skill**, which tells Claude when to use the tool and how to find removed
  lines.

What the hook leaves alone:

- output under about 6,000 characters (roughly 1,500 tokens)
- output that doesn't look like a log
- commands that read files or diffs exactly (`cat`, `head`, `tail`, `grep`,
  `sed`, `git diff`, `git show`, `git log`, ...), also when quoted or wrapped
  (`'cat' f`, `sudo -n cat f`, `bash -c 'cat f'`, `ls | xargs cat`)
- command lines it cannot read with confidence: `$(...)`, backticks, `eval`,
  comments, shell keywords (`if`, `for`, `while`, `{ ... }`), and program names
  built from variables or wildcards (`"$READER" f`). Commands written that way
  are left unshortened even when they would have been safe to shorten.
- background commands
- anything that already ran through `prompt-sieve`

If anything goes wrong, the hook prints nothing and Claude sees the original output.

| Setting | Effect |
|---|---|
| `PROMPTSIEVE_HOOK=off` | disable the hook without uninstalling |
| `PROMPTSIEVE_HOOK_MIN_CHARS=N` | only consider output at least `N` characters long |
| `PROMPTSIEVE_LOG_DIR=DIR` | where full outputs are saved |

Set these in your shell, or under `env` in Claude Code's `settings.json`.

On Windows, the hook and launcher are POSIX shell scripts, so they need Git Bash,
which Claude Code normally uses for its Bash tool.

### Codex

Codex supports an explicit wrapper, an advisory skill, and an optional command
rewrite hook. Installing the skill alone does not intercept tools:

```bash
pipx install git+https://github.com/HRY47/prompt-sieve   # or: pip install .
prompt-sieve install codex                                 # ~/.agents/skills/prompt-sieve
prompt-sieve install codex --scope project                 # .agents/skills/prompt-sieve in this repo
```

Restart Codex if the skill does not appear. The skill tells Codex to run noisy
commands as:

```bash
prompt-sieve run -- pytest -q
```

For supported Codex versions, opt into the POSIX hook separately:

```bash
prompt-sieve install codex --scope project --with-hook
# remove our hook and skill, preserving unrelated hook handlers:
prompt-sieve install codex --scope project --with-hook --uninstall
```

The installer merges a `PreToolUse` handler into `.codex/hooks.json` and pins the
installed Python/package location. It preserves other handlers and does not
change Codex trust settings. Restart Codex and complete its project hook trust
review. The hook rewrites simple foreground `pytest`, `python -m pytest`, and
`cargo test/check` commands through the wrapper. It skips complex shell syntax,
background commands, explicit escalation requests, source readers and commands
already wrapped. Use the explicit wrapper for other diagnostics.

The current [Codex hook contract](https://developers.openai.com/codex/hooks)
supports command rewriting through `PreToolUse.updatedInput`; a Claude-style
`updatedToolOutput` replacement is not documented. Hook errors can fail open,
and configuration sources merge. Installation is not proof of activation:
verify the shortened-output footer and recoverable original. Native Windows
hook execution is not supported by this POSIX launcher; use WSL.

For controlled experiments, use the same project diagnostic entrypoint in both
conditions and let the harness select its route. The versioned
[activation protocol](benchmarks/activation-v2/README.md) separates this wrapper
effectiveness test from optional-hook and agent-selected adoption tests.

`run` works the same everywhere, including with other agents and in scripts:

- the command runs without a shell, and its exit status is returned unchanged
- stdout and stderr are merged in order
- short or non-log output is passed through byte for byte
- shortened output ends with a footer naming the saved full log, which holds
  the command's exact bytes

`prompt-sieve install claude-code` installs only the skill into
`~/.claude/skills`, for those who don't want the hook. Remove either skill with
`--uninstall`. The installer never overwrites a skill folder it did not create
unless you pass `--force`.

### Where the full output goes

Whenever output is shortened, the complete text is saved first, to a private
folder (permissions `700`, files `600`):

- in the Claude Code plugin: its data folder
- elsewhere: `~/.cache/prompt-sieve/logs`, or `%LOCALAPPDATA%\prompt-sieve\logs` on Windows

If the full output can't be saved, nothing is shortened: you get the original.

The log folder may not contain symbolic links anywhere below your home
directory. Your home directory itself may be a link.

- **Linux and macOS:** this is enforced without following any link, even one
  swapped in mid-write. The log folder must be owned by you and is set to
  `700`.
- **Windows:** every output is saved into a brand-new folder that Python
  creates for your account and administrators only, whatever the parent folder
  allows. That needs Python 3.11.10+, 3.12.4+ or 3.13+. On older Python
  versions nothing is saved, so nothing is shortened. Parent folders are
  checked for links first, which can't rule out a race by another process
  running as you.

Files are pruned after 7 days, keeping at most 200. They can contain anything
the command printed, including secrets, so treat them like the terminal output
itself. `prompt-sieve run --no-save` skips saving.

## License and prior art

The package is MIT licensed; optional dependencies and model weights retain
their own licenses. [LLMLingua](https://github.com/microsoft/LLMLingua) supplies
the optional pruning backend. Related projects include
[token-compact](https://github.com/theosib/token-compact) and
[PromptMin](https://github.com/DelvyG/promptmin).
