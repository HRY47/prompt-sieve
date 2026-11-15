# GitHub issue #5 — real-agent pilot preparation

**Awaiting approval. No live coding-agent sessions have been launched.**

Plan SHA-256: `c7544af608e2db20849c9cd037144a9b3387d6d3a091abe4bcd761effe07030c`  
Corpus SHA-256: `ee741c382c54fdd69d5ffef4786c747d0e6064e24170c7a9835ad0d4320fded6`  
Implementation SHA-256: `310d7108f186c384a2e69b9aaaddc18a2b7c819f16f4b71fa4dd8e7cc5aa6690`

## Environment and activation

| Environment | Installed/authenticated | PromptSieve state |
|---|---|---|
| WSL Codex | 0.169.0; ChatGPT / Plus reported locally | Source-backed project wrapper is tested locally; model-visible activation awaits a live transcript. User/global skill absent. |
| Windows Claude Code | 2.1.241; claude.ai / firstParty / Pro reported by native CLI | No installed PromptSieve plugin reported. Current POSIX harness cannot launch this native executable directly. Deferred; zero Claude sessions requested. |
| Free local agent model | Ollama/LM Studio executable and standard model stores not found in checked locations | No local coding-agent model endpoint was verified. |

The checkout reports PromptSieve 0.2.0 but existing distribution metadata reports 0.1.1; the pilot explicitly uses the fingerprinted checkout through project-local launchers. It does not assume the global package is current. Windows status/plugin checks were read-only and needed WSL interop outside the command sandbox. No model prompt was supplied. Credentials, emails and account IDs were excluded from this report.

The local Codex filesystem sandbox probe passed outside the enclosing command sandbox: baseline output stayed unchanged, enabled output compressed, telemetry was writable, and grader/authentication sentinels could not be modified. The nested-sandbox attempt failed before executing a workload; that negative result is retained in `sandbox-nested.json`, with the successful host result in `sandbox-host.json`. Launch must use the standalone WSL host (or an explicitly approved host command), retaining the inner workspace sandbox. The launcher repeats a model-free sandbox check before any model call.

## Exact requested execution

- Agent: Codex CLI 0.169.0; explicit model `gpt-6.1-terra`, reasoning `medium`, default/standard speed. The local cached model catalog lists this model and effort; remote availability is not proven without a session.
- Five new tasks × baseline/enabled × one attempt = **10 sessions maximum**. Zero harness retries, no automatic replacement model, no delegated agents, no web search, no continuation/resume.
- Each session has a 180-second wall limit: at most 30 minutes of agent execution, plus local setup and verification. This is a time limit, not a token or dollar cap.
- Existing ChatGPT subscription credentials only (`forced_login_method="chatgpt"`). No API key fallback or credit purchase/top-up is authorized. Credentials are bound into an owner-only temporary CLI configuration after approval, outside the task repositories and evidence; they are never exported.
- New Git clones with identical revisions/files per pair. The ten pristine preview clones are under ignored `benchmark-results/pilot-v1/prepared/`. Launch reconstructs fresh clones from the same frozen task definitions. Relative `./tools/` commands survive a login-shell PATH reset. Only the transport directory is additionally writable; broad temporary-directory write access is disabled.
- Stop after a pair if actual provider input/output usage is missing, or if a long-output optimized task has no verified model-visible compression. Task failures/regressions remain recorded and never count as successful savings.

## Cost and subscription limits

**Maximum possible dollar/credit cost is not determinable from the inspected CLI/account metadata.** Codex exposes no hard USD cap in `exec --help`; remaining subscription allowance and purchased-credit balance were not retrieved. Subscription runs can consume usage limits and may draw existing credits. This approval must explicitly acknowledge that uncertainty; the pilot is not described as free. No remote run is authorized by preparing this plan. If a strict monetary ceiling is required, keep launch blocked until billing-side controls or a verified free local endpoint exist. [OpenAI authentication](https://developers.openai.com/codex/auth) distinguishes subscription and API login; [Codex pricing and limits](https://developers.openai.com/codex/pricing) explains allowance and existing-credit usage. API-equivalent prices, if calculable from reported usage, are estimates and cannot establish subscription money saved.

## Five fresh tasks and independent criteria

| Task | Success criterion |
|---|---|
| pilot-dag-scheduler | Deterministic dependency order; missing nodes, duplicate edges, cycles; independent permutation oracle. |
| pilot-stream-lines | UTF-8 and CRLF across every chunk boundary; empty/trailing lines and invalid bytes. |
| pilot-sqlite-batch | Rollback on partial failure; missing products, duplicate updates, and outer-transaction preservation. |
| pilot-junit-summary | Nested/namespaced XML, status precedence, fractional duration, and invalid duration rejection. |
| pilot-shell-quoting | POSIX quoting roundtrips over seeded adversarial argument strings; short-output pass-through control. |

The suite is disjoint from all 24 prior benchmark IDs. Four tasks execute 120 meaningful parameterized pytest cases plus a regression; no generated passing log lines are substituted for test execution. The shell-quoting task is a deliberately short pass-through control. All original sources must fail independent checks and all reference repairs must pass both public and independent checks. References and private criteria stay outside each agent repository. Task definitions and source hashes are frozen before any live run.

## Offline dry run

Completed 10 deterministic wrapper attempts; 10 oracle checks passed. These are local contract/scoring checks, not agent task success. Every preview baseline/optimized pair has identical initial Git revision and fails its unrepaired success criteria. Hook enabled/disabled and Codex skill installation/transport are separately checked locally; actual native-Claude host acceptance remains unverified.

| Task | Dry baseline text tokens | Dry enabled text tokens | Independent oracle checks B / O |
|---|---:|---:|---|
| pilot-dag-scheduler | 2448 | 358 | True / True |
| pilot-stream-lines | 2570 | 359 | True / True |
| pilot-sqlite-batch | 2579 | 367 | True / True |
| pilot-junit-summary | 2633 | 424 | True / True |
| pilot-shell-quoting | 366 | 365 | True / True |

These are local `o200k_base` encoding counts (or the declared dry-run counter), not actual tokens billed by the selected target model. PromptSieve instructions, wrapper metadata, and output footers are included in separate request proxies. Unknown target-tokenizer mapping and repeated agent context remain limitations.

## Actual usage and effectiveness

| Task | Baseline reported input / output / cached | Enabled reported input / output / cached | Actual success B / O |
|---|---|---|---|
| pilot-dag-scheduler | not run | not run | not run / not run |
| pilot-stream-lines | not run | not run | not run / not run |
| pilot-sqlite-batch | not run | not run | not run / not run |
| pilot-junit-summary | not run | not run | not run / not run |
| pilot-shell-quoting | not run | not run | not run / not run |

Actual provider input, output, reasoning and cache usage, runtime, compressor pipeline overhead, success, regressions and visibility evidence will be exported per attempt to JSON/CSV. Absent usage stays null. CLI-reported usage is never derived from the local tokenizer. Failures, retries internal to the CLI when observable, and early stops remain in results. Private tool/terminal evidence, final source and independent failure diagnostics stay under ignored `benchmark-results/`; credentials and reasoning items are excluded. Five unrepeated task pairs give weak uncertainty estimates and cannot establish general real-world effectiveness. No README savings claim is warranted from preparation or this small pilot alone.

Nothing has been posted to GitHub, pushed, or released. Compression algorithms have not changed.
